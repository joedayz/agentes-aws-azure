output "lambda_name" {
  value = aws_lambda_function.tools.function_name
}

output "dashboard_url" {
  value = "https://${var.region}.console.aws.amazon.com/cloudwatch/home?region=${var.region}#dashboards:name=${aws_cloudwatch_dashboard.agent.dashboard_name}"
}

output "alarm_name" {
  value = aws_cloudwatch_metric_alarm.output_tokens.alarm_name
}
