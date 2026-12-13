terraform {
  required_version = ">= 1.4.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.6"
    }
  }
}

provider "aws" {
  region = "us-east-1"
}

module "finops_scanner" {
  source = "../../stacks/finops-scanner"

  environment            = "dev"
  source_dir             = "${path.module}/../../../scanner-src"
  enable_scheduler       = false
  enable_findings_bucket = false
  enable_cost_explorer   = false
  alert_email            = "jd1346@gmail.com"
}