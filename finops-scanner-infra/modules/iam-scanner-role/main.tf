data "aws_iam_policy_document" "assume_role" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "AWS"
      identifiers = var.trusted_principal_arns
    }

    dynamic "condition" {
      for_each = var.external_id != null ? [var.external_id] : []
      content {
        test     = "StringEquals"
        variable = "sts:ExternalId"
        values   = [condition.value]
      }
    }
  }
}

resource "aws_iam_role" "this" {
  name               = var.role_name
  assume_role_policy = data.aws_iam_policy_document.assume_role.json
  tags               = var.tags
}

data "aws_iam_policy_document" "finops_readonly" {
  statement {
    sid    = "ZombieResourceDiscovery"
    effect = "Allow"
    actions = [
      "ec2:DescribeVolumes",
      "ec2:DescribeAddresses",
      "ec2:DescribeSnapshots",
      "ec2:DescribeInstances",
      "ec2:DescribeImages",
      "ec2:DescribeRegions",
      "rds:DescribeDBInstances",
      "rds:DescribeDBSnapshots",
      "elasticloadbalancing:DescribeLoadBalancers",
      "elasticloadbalancing:DescribeTargetHealth",
      "logs:DescribeLogGroups",
      "cloudwatch:GetMetricStatistics",
      "tag:GetResources"
    ]
    resources = ["*"]
  }

  dynamic "statement" {
    for_each = var.enable_cost_explorer ? [1] : []
    content {
      sid    = "CostExplorerRead"
      effect = "Allow"
      actions = [
        "ce:GetCostAndUsage",
        "ce:GetCostForecast"
      ]
      resources = ["*"]
    }
  }
}

resource "aws_iam_policy" "finops_readonly" {
  name   = "${var.role_name}-policy"
  policy = data.aws_iam_policy_document.finops_readonly.json
  tags   = var.tags
}

resource "aws_iam_role_policy_attachment" "this" {
  role       = aws_iam_role.this.name
  policy_arn = aws_iam_policy.finops_readonly.arn
}