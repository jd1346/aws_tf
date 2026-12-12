module "finops_scanner" {
  source = "../../stacks/finops-scanner"

  environment                 = "prod"
  source_dir                  = "${path.module}/../../../scanner-src"
  enable_scheduler            = true
  schedule_expression         = "cron(0 2 ? * MON *)"
  enable_findings_bucket      = true
  enable_cost_explorer        = true
  snapshot_age_threshold_days = 90
}