terraform {
  backend "s3" {
    bucket       = "finops-scanner-tfstate-667556708547"
    key          = "finops-scanner/dev/terraform.tfstate"
    region       = "us-east-1"
    encrypt      = true
    use_lockfile = true
  }
}