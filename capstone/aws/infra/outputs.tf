output "region" {
  value = var.region
}

output "knowledge_base_id" {
  value = aws_bedrockagent_knowledge_base.handbook.id
}

output "data_source_id" {
  value = aws_bedrockagent_data_source.docs.data_source_id
}

output "lambda_name" {
  value = aws_lambda_function.tools.function_name
}

output "guardrail_id" {
  value = aws_bedrock_guardrail.support.guardrail_id
}

output "guardrail_version" {
  value = aws_bedrock_guardrail_version.support.version
}
