# Enterprise Agentic Support Platform on AWS (chapter 32). Everything here is pay per use and is destroyed
# at the end of the lab: terraform destroy -auto-approve
#
#   Lambda (arm64) platform ── Function URL, AWS_IAM auth (no public access)
#        ├── Bedrock: Nova Lite (agents), Nova Micro (router), Titan Text Embeddings v2 (queries)
#        ├── DynamoDB on-demand: journal, approvals, ledger, audit, sessions
#        ├── Lambda carrier (the external tracking API; reserved concurrency 0 = outage)
#        └── SSM SecureString: the key that signs user tokens
#   CloudWatch Logs, 1 day retention: one JSON line per OpenTelemetry span

terraform {
  required_version = ">= 1.6"
  required_providers {
    aws    = { source = "hashicorp/aws", version = ">= 5.70" }
    random = { source = "hashicorp/random", version = ">= 3.6" }
  }
}

provider "aws" {
  region = "us-east-1"
  default_tags { tags = { project = "agentes-aws-azure", chapter = "32", lifecycle = "lab-destroy-after" } }
}

variable "chaos" {
  description = "Lab-only fault injection (scenarios 6 and 7). Must be \"0\" outside the lab."
  type        = string
  default     = "1"
}

resource "random_id" "suffix" { byte_length = 3 }
resource "random_password" "token_key" {
  length  = 48
  special = false
}

locals {
  name   = "joedayz-platform-${random_id.suffix.hex}"
  tables = { journal = ["run_id", "seq"], approvals = ["id", null], ledger = ["pk", null], audit = ["chain", "seq"], sessions = ["session", "seq"] }
}

data "aws_caller_identity" "me" {}

resource "aws_dynamodb_table" "t" {
  for_each     = local.tables
  name         = "${local.name}-${each.key}"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = each.value[0]
  range_key    = each.value[1]
  attribute {
    name = each.value[0]
    type = "S"
  }
  dynamic "attribute" {
    for_each = each.value[1] == null ? [] : [each.value[1]]
    content {
      name = attribute.value
      type = "N"
    }
  }
}

resource "aws_ssm_parameter" "token_key" {
  name  = "/${local.name}/token-key"
  type  = "SecureString"
  value = random_password.token_key.result
}

resource "aws_cloudwatch_log_group" "platform" {
  name              = "/aws/lambda/${local.name}"
  retention_in_days = 1
}

resource "aws_cloudwatch_log_group" "carrier" {
  name              = "/aws/lambda/${local.name}-carrier"
  retention_in_days = 1
}

data "aws_iam_policy_document" "assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "platform" {
  name               = "${local.name}-role"
  assume_role_policy = data.aws_iam_policy_document.assume.json
}

resource "aws_iam_role" "carrier" {
  name               = "${local.name}-carrier-role"
  assume_role_policy = data.aws_iam_policy_document.assume.json
}

data "aws_iam_policy_document" "platform" {
  statement {
    sid       = "Logs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.platform.arn}:*"]
  }
  statement {
    sid       = "State"
    actions   = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:Query", "dynamodb:Scan", "dynamodb:DeleteItem"]
    resources = [for t in aws_dynamodb_table.t : t.arn]
  }
  statement {
    sid     = "Models"
    actions = ["bedrock:InvokeModel"]
    resources = [
      "arn:aws:bedrock:us-east-1:${data.aws_caller_identity.me.account_id}:inference-profile/us.amazon.nova-lite-v1:0",
      "arn:aws:bedrock:us-east-1:${data.aws_caller_identity.me.account_id}:inference-profile/us.amazon.nova-micro-v1:0",
      "arn:aws:bedrock:*::foundation-model/amazon.nova-lite-v1:0",
      "arn:aws:bedrock:*::foundation-model/amazon.nova-micro-v1:0",
      "arn:aws:bedrock:us-east-1::foundation-model/amazon.titan-embed-text-v2:0",
    ]
  }
  statement {
    sid       = "TokenKey"
    actions   = ["ssm:GetParameter"]
    resources = [aws_ssm_parameter.token_key.arn]
  }
  statement {
    sid       = "TokenKeyDecrypt"
    actions   = ["kms:Decrypt"]
    resources = ["*"]
    condition {
      test     = "StringEquals"
      variable = "kms:ViaService"
      values   = ["ssm.us-east-1.amazonaws.com"]
    }
  }
  statement {
    sid       = "Carrier"
    actions   = ["lambda:InvokeFunction"]
    resources = [aws_lambda_function.carrier.arn]
  }
}

resource "aws_iam_role_policy" "platform" {
  role   = aws_iam_role.platform.id
  policy = data.aws_iam_policy_document.platform.json
}

resource "aws_iam_role_policy" "carrier" {
  role = aws_iam_role.carrier.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"],
  Resource = "${aws_cloudwatch_log_group.carrier.arn}:*" }] })
}

resource "aws_lambda_function" "carrier" {
  function_name    = "${local.name}-carrier"
  role             = aws_iam_role.carrier.arn
  runtime          = "python3.12"
  architectures    = ["arm64"]
  handler          = "app.aws_handler.carrier_handler"
  filename         = "${path.module}/build/platform.zip"
  source_code_hash = filebase64sha256("${path.module}/build/platform.zip")
  memory_size      = 128
  timeout          = 5
  depends_on       = [aws_cloudwatch_log_group.carrier]
}

resource "aws_lambda_function" "platform" {
  function_name    = local.name
  role             = aws_iam_role.platform.arn
  runtime          = "python3.12"
  architectures    = ["arm64"]
  handler          = "app.aws_handler.handler"
  filename         = "${path.module}/build/platform.zip"
  source_code_hash = filebase64sha256("${path.module}/build/platform.zip")
  memory_size      = 512
  timeout          = 120
  environment {
    variables = {
      TABLES           = jsonencode({ for k, t in aws_dynamodb_table.t : k => t.name })
      CARRIER_FUNCTION = aws_lambda_function.carrier.function_name
      SSM_KEY          = aws_ssm_parameter.token_key.name
      CHAOS            = var.chaos
      VERSION          = "1.0.0"
    }
  }
  depends_on = [aws_cloudwatch_log_group.platform, aws_iam_role_policy.platform]
}

resource "aws_lambda_function_url" "platform" {
  function_name      = aws_lambda_function.platform.function_name
  authorization_type = "AWS_IAM"
}

output "url" { value = aws_lambda_function_url.platform.function_url }
output "function" { value = aws_lambda_function.platform.function_name }
output "carrier_function" { value = aws_lambda_function.carrier.function_name }
output "log_group" { value = aws_cloudwatch_log_group.platform.name }
output "tables" { value = { for k, t in aws_dynamodb_table.t : k => t.name } }
output "ssm_key" { value = aws_ssm_parameter.token_key.name }
