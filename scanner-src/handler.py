import json
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
import boto3
from botocore.exceptions import ClientError

# Rough monthly USD estimates for common waste items
EBS_PRICE_PER_GB = {"gp3": 0.08, "gp2": 0.10, "io1": 0.125, "io2": 0.125, "st1": 0.045, "sc1": 0.015}
EIP_MONTHLY_USD = 3.60
SNAPSHOT_PRICE_PER_GB = 0.05
ALB_BASE_MONTHLY_USD = 16.20
NLB_BASE_MONTHLY_USD = 16.20


def assume_audit_role(role_arn: str):
    sts = boto3.client("sts")
    creds = sts.assume_role(
        RoleArn=role_arn,
        RoleSessionName="finops-scanner-session",
    )["Credentials"]
    return boto3.Session(
        aws_access_key_id=creds["AccessKeyId"],
        aws_secret_access_key=creds["SecretAccessKey"],
        aws_session_token=creds["SessionToken"],
    )


def get_target_regions(session):
    override = os.environ.get("SCAN_REGIONS", "").strip()
    if override:
        return [r.strip() for r in override.split(",") if r.strip()]
    ec2 = session.client("ec2", region_name="us-east-1")
    resp = ec2.describe_regions(AllRegions=False)
    return sorted(r["RegionName"] for r in resp.get("Regions", []))


def get_metric_stat(cw, namespace, metric_name, dimensions, stat, days=14):
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    resp = cw.get_metric_statistics(
        Namespace=namespace,
        MetricName=metric_name,
        Dimensions=dimensions,
        StartTime=start,
        EndTime=end,
        Period=86400,
        Statistics=[stat],
    )
    points = resp.get("Datapoints", [])
    if not points:
        return None
    if stat == "Sum":
        return sum(p["Sum"] for p in points)
    return sum(p[stat] for p in points) / len(points)


def check_unattached_ebs(ec2, region: str):
    findings = []
    paginator = ec2.get_paginator("describe_volumes")
    for page in paginator.paginate(Filters=[{"Name": "status", "Values": ["available"]}]):
        for vol in page["Volumes"]:
            vol_id = vol["VolumeId"]
            size = vol["Size"]
            vtype = vol["VolumeType"]
            cost = round(size * EBS_PRICE_PER_GB.get(vtype, 0.08), 2)
            findings.append({
                "region": region,
                "type": "UNATTACHED_EBS_VOLUME",
                "resource_id": vol_id,
                "details": f"{size} GB ({vtype}) unattached",
                "estimated_monthly_waste_usd": cost,
                "remediation_cli": f"aws ec2 delete-volume --region {region} --volume-id {vol_id}",
            })
    return findings


def check_unassociated_eips(ec2, region: str):
    findings = []
    for addr in ec2.describe_addresses().get("Addresses", []):
        if "AssociationId" not in addr:
            alloc_id = addr.get("AllocationId", addr.get("PublicIp"))
            findings.append({
                "region": region,
                "type": "UNASSOCIATED_ELASTIC_IP",
                "resource_id": alloc_id,
                "details": f"Elastic IP {addr.get('PublicIp')} not associated with any resource",
                "estimated_monthly_waste_usd": EIP_MONTHLY_USD,
                "remediation_cli": f"aws ec2 release-address --region {region} --allocation-id {alloc_id}",
            })
    return findings


def check_old_snapshots(ec2, region: str, max_age_days: int):
    findings = []
    cutoff = datetime.now(timezone.utc) - timedelta(days=max_age_days)
    paginator = ec2.get_paginator("describe_snapshots")
    for page in paginator.paginate(OwnerIds=["self"]):
        for snap in page["Snapshots"]:
            if snap["StartTime"] < cutoff:
                snap_id = snap["SnapshotId"]
                size = snap.get("VolumeSize", 0)
                age = (datetime.now(timezone.utc) - snap["StartTime"]).days
                cost = round(size * SNAPSHOT_PRICE_PER_GB, 2)
                findings.append({
                    "region": region,
                    "type": "OLD_EBS_SNAPSHOT",
                    "resource_id": snap_id,
                    "details": f"{size} GB snapshot, {age} days old (threshold: {max_age_days}d)",
                    "estimated_monthly_waste_usd": cost,
                    "remediation_cli": f"aws ec2 delete-snapshot --region {region} --snapshot-id {snap_id}",
                })
    return findings


def check_idle_load_balancers(elbv2, cw, region: str, lookback_days=14):
    findings = []
    paginator = elbv2.get_paginator("describe_load_balancers")
    for page in paginator.paginate():
        for lb in page["LoadBalancers"]:
            lb_arn = lb["LoadBalancerArn"]
            lb_name = lb["LoadBalancerName"]
            lb_type = lb["Type"]
            cw_dim_value = lb_arn.split("loadbalancer/")[-1]

            if lb_type == "application":
                total = get_metric_stat(
                    cw, "AWS/ApplicationELB", "RequestCount",
                    [{"Name": "LoadBalancer", "Value": cw_dim_value}],
                    "Sum", lookback_days,
                )
                est_cost = ALB_BASE_MONTHLY_USD
            elif lb_type == "network":
                total = get_metric_stat(
                    cw, "AWS/NetworkELB", "ProcessedBytes",
                    [{"Name": "LoadBalancer", "Value": cw_dim_value}],
                    "Sum", lookback_days,
                )
                est_cost = NLB_BASE_MONTHLY_USD
            else:
                continue

            if total is None or total == 0:
                findings.append({
                    "region": region,
                    "type": "IDLE_LOAD_BALANCER",
                    "resource_id": lb_name,
                    "details": f"{lb_type.upper()} with 0 traffic over the last {lookback_days} days",
                    "estimated_monthly_waste_usd": est_cost,
                    "remediation_cli": f"aws elbv2 delete-load-balancer --region {region} --load-balancer-arn {lb_arn}",
                })
    return findings


def check_underutilized_ec2(ec2, cw, region: str, cpu_threshold=5.0, lookback_days=14):
    findings = []
    paginator = ec2.get_paginator("describe_instances")
    for page in paginator.paginate(Filters=[{"Name": "instance-state-name", "Values": ["running"]}]):
        for res in page["Reservations"]:
            for inst in res["Instances"]:
                inst_id = inst["InstanceId"]
                inst_type = inst["InstanceType"]
                tags = {t["Key"]: t["Value"] for t in inst.get("Tags", [])}
                if tags.get("FinOpsExempt", "").lower() == "true":
                    continue

                avg_cpu = get_metric_stat(
                    cw, "AWS/EC2", "CPUUtilization",
                    [{"Name": "InstanceId", "Value": inst_id}],
                    "Average", lookback_days,
                )
                if avg_cpu is not None and avg_cpu < cpu_threshold:
                    findings.append({
                        "region": region,
                        "type": "UNDERUTILIZED_EC2_INSTANCE",
                        "resource_id": inst_id,
                        "details": f"{inst_type} averaged {avg_cpu:.2f}% CPU over {lookback_days} days",
                        "estimated_monthly_waste_usd": 0.0,
                        "remediation_cli": f"aws ec2 stop-instances --region {region} --instance-ids {inst_id}",
                    })
    return findings


def scan_region(session, region: str, max_snap_age: int):
    ec2 = session.client("ec2", region_name=region)
    elbv2 = session.client("elbv2", region_name=region)
    cw = session.client("cloudwatch", region_name=region)

    region_findings = []
    region_errors = []

    checks = [
        ("ebs", lambda: check_unattached_ebs(ec2, region)),
        ("eip", lambda: check_unassociated_eips(ec2, region)),
        ("snapshots", lambda: check_old_snapshots(ec2, region, max_snap_age)),
        ("load_balancers", lambda: check_idle_load_balancers(elbv2, cw, region)),
        ("ec2_cpu", lambda: check_underutilized_ec2(ec2, cw, region)),
    ]

    for name, fn in checks:
        try:
            region_findings.extend(fn())
        except ClientError as exc:
            region_errors.append({"region": region, "detector": name, "error": str(exc)})

    return region_findings, region_errors


def lambda_handler(event, context):
    env = os.environ.get("ENVIRONMENT", "dev")
    role_arn = event.get("role_arn") or os.environ["LOCAL_AUDIT_ROLE_ARN"]
    max_snap_age = int(os.environ.get("SNAPSHOT_MAX_AGE", "90"))
    findings_bucket = os.environ.get("FINDINGS_BUCKET", "")

    session = assume_audit_role(role_arn)
    regions = get_target_regions(session)

    findings = []
    errors = []

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(scan_region, session, r, max_snap_age) for r in regions]
        for future in as_completed(futures):
            reg_findings, reg_errors = future.result()
            findings.extend(reg_findings)
            errors.extend(reg_errors)

    total_waste = round(sum(f["estimated_monthly_waste_usd"] for f in findings), 2)
    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "environment": env,
        "scanned_role_arn": role_arn,
        "regions_scanned": len(regions),
        "finding_count": len(findings),
        "total_estimated_monthly_waste_usd": total_waste,
        "findings": findings,
    }
    if errors:
        report["errors"] = errors

    if findings_bucket:
        s3 = boto3.client("s3")
        key = f"reports/{env}/{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H-%M-%SZ')}.json"
        s3.put_object(
            Bucket=findings_bucket,
            Key=key,
            Body=json.dumps(report, indent=2),
            ContentType="application/json",
        )

    sns_topic_arn = os.environ.get("SNS_TOPIC_ARN", "")
    if sns_topic_arn and findings:
        sns = boto3.client("sns")
        lines = [
            f"FinOps Scan ({env}) across {len(regions)} regions found {len(findings)} item(s) — est. ${total_waste}/mo waste:\n"
        ]
        for f in findings:
            lines.append(
                f"- [{f['region']}] [{f['type']}] {f['resource_id']}: {f['details']} (${f['estimated_monthly_waste_usd']}/mo)\n"
                f"  Fix: {f['remediation_cli']}"
            )
        sns.publish(
            TopicArn=sns_topic_arn,
            Subject=f"FinOps Alert ({env}): {len(findings)} findings (${total_waste}/mo)",
            Message="\n".join(lines),
        )

    return report