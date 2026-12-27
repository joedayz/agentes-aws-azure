variable "region" {
  description = "AWS region"
  type        = string
  default     = "us-east-1"
}

variable "name_prefix" {
  description = "Prefix for resource names"
  type        = string
  default     = "course-agent-tf"
}

variable "output_token_alarm_threshold" {
  description = "Alarm when the agent produces more output tokens than this in one hour"
  type        = number
  default     = 20000
}

variable "model_id" {
  description = "Model (or inference profile) id shown in the Bedrock widgets of the dashboard"
  type        = string
  default     = "us.amazon.nova-lite-v1:0"
}

variable "enable_invocation_logging" {
  description = "Turn on Bedrock model invocation logging for the whole account and region. It STORES PROMPTS AND ANSWERS in CloudWatch Logs for 7 days, and it is a singleton that replaces any existing configuration. Keep it off in production unless you need it."
  type        = bool
  default     = false
}
