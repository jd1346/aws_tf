output "lambda_function_name" {
  value = module.worker.function_name
}

output "local_audit_role_arn" {
  value = module.local_audit_role.role_arn
}

output "findings_bucket_name" {
  value = var.enable_findings_bucket ? aws_s3_bucket.findings[0].id : null
}