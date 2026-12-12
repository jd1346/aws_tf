variable "project" {
  type    = string
  default = "finops-scanner"
}

variable "environment" {
  type = string
}

variable "source_dir" {
  type = string
}

variable "enable_scheduler" {
  type    = bool
  default = false
}

variable "schedule_expression" {
  type    = string
  default = "cron(0 2 ? * MON *)" # Weekly Monday 02:00 UTC
}

variable "enable_findings_bucket" {
  type    = bool
  default = false
}

variable "enable_cost_explorer" {
  type    = bool
  default = false
}

variable "snapshot_age_threshold_days" {
  type    = number
  default = 90
}

variable "external_target_role_arns" {
  type    = list(string)
  default = []
}

variable "tags" {
  type    = map(string)
  default = {}
}

variable "alert_email" {
  type    = string
  default = ""
}