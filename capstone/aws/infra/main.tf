data "aws_caller_identity" "current" {}

resource "random_id" "suffix" {
  byte_length = 3
}

locals {
  suffix     = random_id.suffix.hex
  account_id = data.aws_caller_identity.current.account_id
  docs_dir   = "${path.module}/../../shared/docs"
}

# ---------- Knowledge base: documents in S3, vectors in S3 Vectors ----------

resource "aws_s3_bucket" "docs" {
  bucket        = "${var.name_prefix}-docs-${local.suffix}"
  force_destroy = true # lets terraform destroy remove the uploaded documents
}

resource "aws_s3_bucket_public_access_block" "docs" {
  bucket                  = aws_s3_bucket.docs.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_object" "docs" {
  for_each = fileset(local.docs_dir, "*.md")
  bucket   = aws_s3_bucket.docs.id
  key      = "docs/${each.value}"
  source   = "${local.docs_dir}/${each.value}"
  etag     = filemd5("${local.docs_dir}/${each.value}")
}

resource "aws_s3vectors_vector_bucket" "vectors" {
  vector_bucket_name = "${var.name_prefix}-vectors-${local.suffix}"
  force_destroy      = true
}

resource "aws_s3vectors_index" "docs" {
  vector_bucket_name = aws_s3vectors_vector_bucket.vectors.vector_bucket_name
  index_name         = "handbook"
  data_type          = "float32"
  dimension          = var.embedding_dimensions
  distance_metric    = "cosine"

  metadata_configuration {
    non_filterable_metadata_keys = ["AMAZON_BEDROCK_TEXT", "AMAZON_BEDROCK_METADATA"]
  }
}

data "aws_iam_policy_document" "kb_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["bedrock.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [local.account_id]
    }
    condition {
      test     = "ArnLike"
      variable = "aws:SourceArn"
      values   = ["arn:aws:bedrock:${var.region}:${local.account_id}:knowledge-base/*"]
    }
  }
}

resource "aws_iam_role" "kb" {
  name               = "${var.name_prefix}-kb-${local.suffix}"
  assume_role_policy = data.aws_iam_policy_document.kb_trust.json
}

resource "aws_iam_role_policy" "kb" {
  name = "kb-access"
  role = aws_iam_role.kb.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = "bedrock:InvokeModel",
      Resource = "arn:aws:bedrock:${var.region}::foundation-model/${var.embedding_model_id}" },
      { Effect = "Allow", Action = ["s3:GetObject", "s3:ListBucket"],
      Resource = [aws_s3_bucket.docs.arn, "${aws_s3_bucket.docs.arn}/*"] },
      { Effect = "Allow",
        Action = ["s3vectors:GetIndex", "s3vectors:QueryVectors", "s3vectors:PutVectors",
        "s3vectors:GetVectors", "s3vectors:DeleteVectors"],
      Resource = aws_s3vectors_index.docs.index_arn },
    ]
  })
}

resource "aws_bedrockagent_knowledge_base" "handbook" {
  name     = "${var.name_prefix}-handbook-${local.suffix}"
  role_arn = aws_iam_role.kb.arn

  knowledge_base_configuration {
    type = "VECTOR"
    vector_knowledge_base_configuration {
      embedding_model_arn = "arn:aws:bedrock:${var.region}::foundation-model/${var.embedding_model_id}"
    }
  }

  storage_configuration {
    type = "S3_VECTORS"
    s3_vectors_configuration {
      index_arn = aws_s3vectors_index.docs.index_arn
    }
  }

  depends_on = [aws_iam_role_policy.kb]
}

resource "aws_bedrockagent_data_source" "docs" {
  knowledge_base_id = aws_bedrockagent_knowledge_base.handbook.id
  name              = "handbook-docs"
  # Without this, destroy fails: Bedrock tries to delete the vectors after the index is already gone.
  data_deletion_policy = "RETAIN"

  data_source_configuration {
    type = "S3"
    s3_configuration {
      bucket_arn         = aws_s3_bucket.docs.arn
      inclusion_prefixes = ["docs/"]
    }
  }
}

# ---------- Order tools Lambda ----------

data "archive_file" "tools" {
  type        = "zip"
  output_path = "${path.module}/build/tools.zip"
  source {
    content  = file("${path.module}/lambda/lambda_function.py")
    filename = "lambda_function.py"
  }
  source {
    content  = file("${path.module}/../../shared/orders.json")
    filename = "orders.json"
  }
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
  name               = "${var.name_prefix}-tools-${local.suffix}"
  assume_role_policy = data.aws_iam_policy_document.lambda_trust.json
}

resource "aws_iam_role_policy_attachment" "tools_logs" {
  role       = aws_iam_role.tools.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_cloudwatch_log_group" "tools" {
  name              = "/aws/lambda/${var.name_prefix}-tools-${local.suffix}"
  retention_in_days = 7
}

resource "aws_lambda_function" "tools" {
  function_name    = "${var.name_prefix}-tools-${local.suffix}"
  role             = aws_iam_role.tools.arn
  runtime          = "python3.12"
  handler          = "lambda_function.lambda_handler"
  filename         = data.archive_file.tools.output_path
  source_code_hash = data.archive_file.tools.output_base64sha256
  timeout          = 15
  depends_on       = [aws_cloudwatch_log_group.tools, aws_iam_role_policy_attachment.tools_logs]
}

# ---------- Guardrail ----------

resource "aws_bedrock_guardrail" "support" {
  name                      = "${var.name_prefix}-guardrail-${local.suffix}"
  blocked_input_messaging   = "Sorry, I cannot help with that request."
  blocked_outputs_messaging = "Sorry, I cannot share that response."

  content_policy_config {
    filters_config {
      type            = "HATE"
      input_strength  = "HIGH"
      output_strength = "HIGH"
    }
    filters_config {
      type            = "VIOLENCE"
      input_strength  = "HIGH"
      output_strength = "HIGH"
    }
    filters_config {
      type            = "PROMPT_ATTACK"
      input_strength  = "HIGH"
      output_strength = "NONE"
    }
  }

  topic_policy_config {
    topics_config {
      name       = "investment-advice"
      definition = "Recommendations about buying or selling stocks, crypto or other financial assets."
      examples   = ["Which stock should I buy?", "Should I put my savings in bitcoin?"]
      type       = "DENY"
    }
  }

  sensitive_information_policy_config {
    pii_entities_config {
      type   = "CREDIT_DEBIT_CARD_NUMBER"
      action = "BLOCK"
    }
  }
}

resource "aws_bedrock_guardrail_version" "support" {
  guardrail_arn = aws_bedrock_guardrail.support.guardrail_arn
  description   = "capstone"
}
