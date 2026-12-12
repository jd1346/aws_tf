
```markdown
# AWS FinOps Cost-Waste Scanner

A modular, serverless AWS FinOps micro-tool built with **Terraform** and **Python (`boto3`)**. It runs a read-only AWS Lambda scanner that assumes a dedicated audit IAM role, detects common cloud cost waste, estimates monthly savings, and optionally emails a report with exact AWS CLI remediation commands via Amazon SNS.

---

## Architecture & Repository Layout

```text
aws_tf/
├── .gitignore
├── README.md
├── scanner-src/
│   └── handler.py                       # Python Lambda scanner (5 waste detectors)
└── finops-scanner-infra/
    ├── environments/
    │   └── dev/
    │       └── main.tf                  # Dev environment root (on-demand, $0/mo)
    ├── stacks/
    │   └── finops-scanner/
    │       ├── main.tf                  # Composes worker, audit role, scheduler, S3, SNS
    │       └── variables.tf             # Feature flags and stack inputs
    └── modules/
        ├── iam-scanner-role/            # Read-only audit role assumed via STS
        ├── lambda-worker/               # Lambda function, execution role, CloudWatch logs
        └── notifications/               # Optional SNS topic and email subscription

```

---

## What It Detects

The scanner is **strictly read-only**—it never modifies or deletes AWS resources. Every finding includes an estimated monthly waste figure and a copy-paste AWS CLI command to remediate it.

| Detector | Condition Flagged | Default Threshold |
| --- | --- | --- |
| **Unattached EBS Volumes** | Volumes in `available` state | Immediate |
| **Unassociated Elastic IPs** | Allocated EIPs not bound to a resource | Immediate |
| **Old EBS Snapshots** | Self-owned snapshots older than threshold | `90` days (`SNAPSHOT_MAX_AGE`) |
| **Idle Load Balancers** | ALBs with `0` `RequestCount` or NLBs with `0` `ProcessedBytes` | 14-day CloudWatch lookback |
| **Underutilized EC2 Instances** | Running instances averaging `< 5%` CPU (skips tag `FinOpsExempt=true`) | 14-day CloudWatch lookback |

---

## Estimated Cost

* **`dev` environment:** **$0.00/month** (falls within AWS permanent free tiers for Lambda, CloudWatch Logs/Metrics, and SNS email notifications; scheduler, S3 bucket, and Cost Explorer are disabled by default).
* **`prod` environment:** **~$0.05–$0.25/month** when enabling the S3 findings bucket and weekly Cost Explorer API queries (`$0.01/request`).

---

## Prerequisites

* [Terraform](https://developer.hashicorp.com/terraform/downloads) `>= 1.4.0`
* [AWS CLI](https://aws.amazon.com/cli/) configured with credentials for your target account
* AWS Provider `~> 6.0` and Archive Provider `~> 2.4`

---

## Quick Start (Dev)

1. **Navigate to the `dev` environment:**
```powershell
cd finops-scanner-infra/environments/dev

```


2. **Initialize and deploy:**
```powershell
terraform init
terraform apply

```


*(If `alert_email` is configured in `main.tf`, check your inbox and click **Confirm subscription** on the AWS SNS email before testing alerts.)*
3. **Invoke the scanner manually:**
```powershell
aws lambda invoke `
  --function-name finops-scanner-dev `
  --region us-east-1 `
  --cli-binary-format raw-in-base64-out `
  --payload '{}' `
  response.json

Get-Content response.json

```


4. **Tear down when finished testing:**
```powershell
terraform destroy

```



---

## Configuration Flags (`stacks/finops-scanner`)

| Variable | Default | Description |
| --- | --- | --- |
| `environment` | *(required)* | Environment label (`dev`, `prod`) |
| `source_dir` | *(required)* | Path to `scanner-src` directory |
| `alert_email` | `""` | Email address for SNS alerts (omits SNS module if empty) |
| `enable_scheduler` | `false` | Creates an EventBridge cron rule (`cron(0 2 ? * MON *)`) |
| `enable_findings_bucket` | `false` | Creates an S3 bucket to archive JSON scan reports |
| `enable_cost_explorer` | `false` | Grants read-only Cost Explorer permissions to the audit role |
| `snapshot_age_threshold_days` | `90` | Minimum age in days to flag self-owned EBS snapshots |
| `external_target_role_arns` | `[]` | Additional cross-account audit role ARNs the Lambda can assume |

---

## Example Output

```json
{
  "timestamp_utc": "2026-12-12T03:17:35.182400+00:00",
  "environment": "dev",
  "scanned_role_arn": "arn:aws:iam::<account-id>:role/finops-scanner-dev-audit-role",
  "finding_count": 0,
  "total_estimated_monthly_waste_usd": 0,
  "findings": []
}

```

```

Once saved, commit and push it with:

```powershell
git add README.md
git commit -m "Add project README"
git push origin master

```
