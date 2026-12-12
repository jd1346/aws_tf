variable "function_name" {
  type = string
}

variable "source_dir" {
  type        = string
  description = "Path to Python source code directory."
}

variable "handler" {
  type    = string
  default = "handler.lambda_handler"
}

variable "runtime" {
  type    = string
  default = "python3.12"
}

variable "timeout" {
  type    = number
  default = 120
}

variable "memory_size" {
  type    = number
  default = 256
}

variable "log_retention_days" {
  type    = number
  default = 14
}

variable "environment_variables" {
  type    = map(string)
  default = {}
}

variable "target_role_arns" {
  type        = list(string)
  default     = []
  description = "Optional list of cross-account FinOps role ARNs this Lambda can assume."
}

variable "tags" {
  type    = map(string)
  default = {}
}