data "aws_caller_identity" "current" {}

# ---------- Tools Lambda (same function as lesson 04) ----------

data "archive_file" "tools" {
  type        = "zip"
  source_file = "${path.module}/lambda/lambda_function.py"
  output_path = "${path.module}/build/tools.zip"
}

data "aws_iam_policy_document" "lambda_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "tools" {
  name               = "${var.name_prefix}-lambda-role"
  assume_role_policy = data.aws_iam_policy_document.lambda_trust.json
}

resource "aws_iam_role_policy_attachment" "tools_logs" {
  role       = aws_iam_role.tools.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_cloudwatch_log_group" "tools" {
  name              = "/aws/lambda/${var.name_prefix}-tools"
  retention_in_days = 7
}

resource "aws_lambda_function" "tools" {
  function_name    = "${var.name_prefix}-tools"
  role             = aws_iam_role.tools.arn
  runtime          = "python3.12"
  handler          = "lambda_function.lambda_handler"
  filename         = data.archive_file.tools.output_path
  source_code_hash = data.archive_file.tools.output_base64sha256
  timeout          = 15

  depends_on = [aws_cloudwatch_log_group.tools, aws_iam_role_policy_attachment.tools_logs]
}

# ---------- Bedrock invocation logging (optional, stores prompt text) ----------

resource "aws_cloudwatch_log_group" "bedrock" {
  count             = var.enable_invocation_logging ? 1 : 0
  name              = "/aws/bedrock/${var.name_prefix}-invocations"
  retention_in_days = 7
}

data "aws_iam_policy_document" "bedrock_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["bedrock.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [data.aws_caller_identity.current.account_id]
    }
  }
}

resource "aws_iam_role" "bedrock_logging" {
  count              = var.enable_invocation_logging ? 1 : 0
  name               = "${var.name_prefix}-bedrock-logging"
  assume_role_policy = data.aws_iam_policy_document.bedrock_trust.json
}

resource "aws_iam_role_policy" "bedrock_logging" {
  count = var.enable_invocation_logging ? 1 : 0
  name  = "write-invocation-logs"
  role  = aws_iam_role.bedrock_logging[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
      Resource = "${aws_cloudwatch_log_group.bedrock[0].arn}:log-stream:aws/bedrock/modelinvocations"
    }]
  })
}

resource "aws_bedrock_model_invocation_logging_configuration" "this" {
  count = var.enable_invocation_logging ? 1 : 0

  logging_config {
    # Text delivery must be on to log text models. This stores prompts and answers.
    text_data_delivery_enabled      = true
    image_data_delivery_enabled     = false
    embedding_data_delivery_enabled = false

    cloudwatch_config {
      log_group_name = aws_cloudwatch_log_group.bedrock[0].name
      role_arn       = aws_iam_role.bedrock_logging[0].arn
    }
  }

  depends_on = [aws_iam_role_policy.bedrock_logging]
}

# ---------- Dashboard and alarm ----------

resource "aws_cloudwatch_metric_alarm" "output_tokens" {
  alarm_name          = "${var.name_prefix}-output-tokens-high"
  alarm_description   = "The support agent produced too many output tokens in one hour"
  namespace           = "CourseAgents"
  metric_name         = "OutputTokens"
  dimensions          = { Agent = "support" }
  statistic           = "Sum"
  period              = 3600
  evaluation_periods  = 1
  threshold           = var.output_token_alarm_threshold
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
}

resource "aws_cloudwatch_dashboard" "agent" {
  dashboard_name = "${var.name_prefix}-overview"

  dashboard_body = jsonencode({
    widgets = [
      {
        type = "metric", x = 0, y = 0, width = 12, height = 6
        properties = {
          title  = "Agent tokens per 5 min"
          region = var.region
          stat   = "Sum"
          period = 300
          metrics = [
            ["CourseAgents", "InputTokens", "Agent", "support"],
            ["CourseAgents", "OutputTokens", "Agent", "support"]
          ]
        }
      },
      {
        type = "metric", x = 12, y = 0, width = 12, height = 6
        properties = {
          title   = "Agent latency (ms)"
          region  = var.region
          stat    = "Average"
          period  = 300
          metrics = [["CourseAgents", "LatencyMs", "Agent", "support"]]
        }
      },
      {
        type = "metric", x = 0, y = 6, width = 12, height = 6
        properties = {
          title   = "Tool calls"
          region  = var.region
          stat    = "Sum"
          period  = 300
          metrics = [["CourseAgents", "ToolCalls", "Agent", "support"]]
        }
      },
      {
        type = "metric", x = 0, y = 12, width = 12, height = 6
        properties = {
          title  = "Bedrock tokens (all callers, automatic metrics)"
          region = var.region
          stat   = "Sum"
          period = 300
          metrics = [
            ["AWS/Bedrock", "InputTokenCount", "ModelId", var.model_id],
            ["AWS/Bedrock", "OutputTokenCount", "ModelId", var.model_id]
          ]
        }
      },
      {
        type = "metric", x = 12, y = 12, width = 12, height = 6
        properties = {
          title  = "Bedrock invocations and server-side latency"
          region = var.region
          stat   = "Average"
          period = 300
          metrics = [
            ["AWS/Bedrock", "InvocationLatency", "ModelId", var.model_id],
            ["AWS/Bedrock", "Invocations", "ModelId", var.model_id, { stat = "Sum", yAxis = "right" }]
          ]
        }
      },
      {
        type = "metric", x = 12, y = 6, width = 12, height = 6
        properties = {
          title  = "Tools Lambda: invocations and errors"
          region = var.region
          stat   = "Sum"
          period = 300
          metrics = [
            ["AWS/Lambda", "Invocations", "FunctionName", aws_lambda_function.tools.function_name],
            ["AWS/Lambda", "Errors", "FunctionName", aws_lambda_function.tools.function_name]
          ]
        }
      }
    ]
  })
}
