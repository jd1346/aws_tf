variable "role_name" {
  type        = string
  description = "Name of the FinOps scanner IAM role."
}

variable "trusted_principal_arns" {
  type        = list(string)
  description = "ARNs allowed to assume this role (e.g., Lambda execution role or SaaS worker account)."
}

variable "external_id" {
  type        = string
  default     = null
  sensitive   = true
  description = "Optional ExternalId condition for cross-account SaaS security."
}

variable "enable_cost_explorer" {
  type        = bool
  default     = true
  description = "Grant Cost Explorer read permissions (incurs $0.01/API request in AWS)."
}

variable "tags" {
  type    = map(string)
  default = {}
}