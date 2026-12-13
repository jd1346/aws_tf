# AWS FinOps Cost-Waste Scanner & Terraform Drift Governance

A $0/month, serverless AWS FinOps scanner and Infrastructure-as-Code (IaC) governance pipeline built with **Terraform**, **Python 3.12**, **AWS Lambda**, and **GitHub Actions (OIDC)**.

It scans all enabled AWS regions in parallel for cloud waste, manages infrastructure with S3-native Terraform state locking, and automatically detects both tracked state drift and unmanaged AWS resources—generating ready-to-review Terraform `import` HCL artifacts.

---

## Architecture & Capabilities

1. **Parallel Multi-Region Waste Scanner (`scanner-src/`)**
   - Deployed as a read-only Python 3.12 AWS Lambda function in `us-east-1`.
   - Assumes a least-privilege audit role (`finops-scanner-dev-audit-role`) to scan all enabled AWS regions concurrently.
   - Identifies idle and orphaned resources (unattached EBS volumes, unassociated Elastic IPs, old/orphaned snapshots, idle Load Balancers, and idle EC2 instances).
   - Calculates estimated monthly USD waste, generates exact `aws` CLI remediation commands, and sends alerts via Amazon SNS email.

2. **Modular Terraform Infrastructure (`finops-scanner-infra/`)**
   - Layered structure separating environments (`environments/dev`), composable stacks (`stacks/finops-scanner`), and reusable modules (`iam-scanner-role`, `lambda-worker`, `notifications`).
   - **S3 Remote State with Native Locking:** Uses `encrypt = true` and `use_lockfile = true` (Terraform `>= 1.10` native `.tflock` locking) with bucket versioning enabled—no DynamoDB table required.
   - **Ephemeral Dev Workflow:** The S3 state bucket and GitHub OIDC IAM role are provisioned outside `environments/dev`, allowing clean `terraform destroy` teardowns between work sessions while keeping state and CI/CD intact.

3. **Keyless GitHub Actions CI/CD (AWS OIDC)**
   - Authenticates to AWS using `aws-actions/configure-aws-credentials@v6` and an IAM OIDC trust policy pinned to the repository's `sub` claim—no static AWS access keys stored in GitHub Secrets.
   - Enforces `terraform fmt -check`, `terraform init`, and `terraform validate` on every push and pull request.

4. **Automated Drift Detection & Unmanaged Resource Import Generator**
   - **Tracked Drift:** Runs `terraform plan -detailed-exitcode` to flag out-of-band modifications or missing stack resources.
   - **Unmanaged Discovery (`scripts/check_unmanaged.py`):** Compares live AWS resources (`aws_instance`, `aws_ebs_volume`, `aws_lambda_function`) against `terraform show -json`.
   - **Auto-Generated Import HCL:** Writes native `import {}` blocks to `imports.tf` and runs `terraform plan -generate-config-out=generated_unmanaged.tf`. When unmanaged resources are found, both files are uploaded as the **`terraform-unmanaged-imports`** GitHub Actions artifact and linked in the Job Summary.

---

## Repository Structure

```text
aws_tf/
├── .github/
│   └── workflows/
│       └── terraform-drift.yml      # OIDC CI/CD, drift detection & import artifact pipeline
├── finops-scanner-infra/
│   ├── environments/
│   │   └── dev/
│   │       ├── backend.tf           # S3 remote backend with native .tflock locking
│   │       ├── main.tf              # Dev environment root configuration
│   │       └── ...
│   ├── modules/
│   │   ├── iam-scanner-role/        # Least-privilege read-only audit IAM role
│   │   ├── lambda-worker/           # Lambda packaging, execution role, CloudWatch logs
│   │   └── notifications/           # SNS alert topic and email subscription
│   └── stacks/
│       └── finops-scanner/          # Composable FinOps scanner stack
├── scanner-src/
│   └── handler.py                   # Multi-region parallel Python scanner
├── scripts/
│   └── check_unmanaged.py           # Live AWS vs. Terraform state diff & import block generator
├── .gitignore
└── README.md
```

---

## Prerequisites

- **Terraform** `>= 1.10` (required for native S3 `use_lockfile = true`)
- **AWS CLI** v2 configured with permissions to deploy IAM, Lambda, SNS, and S3
- **Python** `3.12+` with `boto3` (for local testing and unmanaged-resource script)
- **One-Time Account Bootstrap (Out-of-Band):**
  - Versioned, private S3 bucket for remote Terraform state
  - AWS IAM OIDC Identity Provider (`https://token.actions.githubusercontent.com`, audience `sts.amazonaws.com`)
  - IAM Role (`github-actions-tf-drift-role`) with `ReadOnlyAccess` and S3 state/lockfile permissions, trusted by this repository's OIDC `sub` claim

---

## Local Usage

### Deploy the Dev Stack
```powershell
cd finops-scanner-infra/environments/dev
terraform init
terraform plan
terraform apply
```

### Run the Scanner On-Demand
```powershell
aws lambda invoke `
  --function-name finops-scanner-dev `
  --region us-east-1 `
  --cli-binary-format raw-in-base64-out `
  --payload '{}' `
  response.json

Get-Content response.json
```

### Tear Down After Working (Keeps S3 State & OIDC Intact)
```powershell
cd finops-scanner-infra/environments/dev
terraform destroy
```

---

## CI/CD & Drift Workflow

The **Terraform CI & Drift Detection** workflow (`.github/workflows/terraform-drift.yml`) runs on:
- Every push or pull request to `master`
- Manual trigger (**Actions > Terraform CI & Drift Detection > Run workflow**)
- Scheduled weekly audit (Mondays at `06:00 UTC`)

### Adopting Unmanaged Resources from Artifacts
1. Open the completed workflow run in the **Actions** tab and click **Summary**.
2. Download the **`terraform-unmanaged-imports`** artifact (contains `imports.tf` and `generated_unmanaged.tf`).
3. Move both files into `finops-scanner-infra/environments/dev/`.
4. Review `generated_unmanaged.tf` and remove any read-only/computed provider attributes (such as `arn` or `create_time`).
5. Run `terraform plan` and `terraform apply` to cleanly import the resource into Terraform state.

---

## Cost Breakdown

| Component | Estimated Monthly Cost |
| :--- | :--- |
| AWS Lambda (on-demand / weekly runs) | $0.00 (Free Tier) |
| Amazon SNS (email alerts) | $0.00 (Free Tier) |
| Amazon S3 (remote state + `.tflock`) | ~$0.00 |
| CloudWatch Logs (7-day retention) | $0.00 (Free Tier) |
| GitHub Actions (CI/CD & drift checks) | $0.00 (Free Tier) |
| **Total** | **~$0.00 / month** |