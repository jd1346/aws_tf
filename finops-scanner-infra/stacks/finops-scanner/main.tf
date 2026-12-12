locals {
  name_prefix = "${var.project}-${var.environment}"
  merged_tags = merge(
    {
      Project     = var.project
      Environment = var.environment
      ManagedBy   = "terraform"
    },
    var.tags
  )
}

resource "aws_s3_bucket" "findings" {
  count         = var.enable_findings_bucket ? 1 : 0
  bucket_prefix = "${local.name_prefix}-reports-"
  force_destroy = var.environment != "prod"
  tags          = local.merged_tags
}

module "worker" {
  source = "../../modules/lambda-worker"

  function_name      = local.name_prefix
  source_dir         = var.source_dir
  log_retention_days = var.environment == "prod" ? 30 : 7
  target_role_arns   = concat([module.local_audit_role.role_arn], var.external_target_role_arns)

  environment_variables = {
    ENVIRONMENT          = var.environment
    LOCAL_AUDIT_ROLE_ARN = module.local_audit_role.role_arn
    SNAPSHOT_MAX_AGE     = tostring(var.snapshot_age_threshold_days)
    FINDINGS_BUCKET      = var.enable_findings_bucket ? aws_s3_bucket.findings[0].id : ""
  }

  tags = local.merged_tags
}

module "local_audit_role" {
  source = "../../modules/iam-scanner-role"

  role_name              = "${local.name_prefix}-audit-role"
  trusted_principal_arns = [module.worker.exec_role_arn]
  enable_cost_explorer   = var.enable_cost_explorer
  tags                   = local.merged_tags
}

resource "aws_cloudwatch_event_rule" "schedule" {
  count               = var.enable_scheduler ? 1 : 0
  name                = "${local.name_prefix}-schedule"
  schedule_expression = var.schedule_expression
  tags                = local.merged_tags
}

resource "aws_cloudwatch_event_target" "lambda" {
  count = var.enable_scheduler ? 1 : 0
  rule  = aws_cloudwatch_event_rule.schedule[0].name
  arn   = module.worker.function_arn
}

resource "aws_lambda_permission" "allow_eventbridge" {
  count         = var.enable_scheduler ? 1 : 0
  statement_id  = "AllowExecutionFromEventBridge"
  action        = "lambda:InvokeFunction"
  function_name = module.worker.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.schedule[0].arn
}

module "notifications" {
  count  = var.alert_email != "" ? 1 : 0
  source = "../../modules/notifications"

  topic_name  = "${local.name_prefix}-alerts"
  alert_email = var.alert_email
  tags        = local.merged_tags
}

resource "aws_iam_role_policy" "lambda_sns_publish" {
  count = var.alert_email != "" ? 1 : 0
  name  = "${local.name_prefix}-sns-publish"
  role  = module.worker.exec_role_name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["sns:Publish"]
      Resource = module.notifications[0].topic_arn
    }]
  })
}