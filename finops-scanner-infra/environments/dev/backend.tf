terraform {
  backend "s3" {
    key          = "finops-scanner/dev/terraform.tfstate"
    encrypt      = true
    use_lockfile = true
  }
}