variable "aws_region" {
  description = "Primary AWS region where the FinOps scanner Lambda and SNS topic are deployed."
  type        = string
  default     = "us-east-1"
}

variable "environment" {
  description = "Deployment environment name (e.g., dev, prod)."
  type        = string
  default     = "dev"
}

variable "alert_email" {
  description = "Email address to receive SNS FinOps waste alerts."
  type        = string
}