import json
import re
import subprocess
import sys
import boto3


def sanitize_name(raw: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_]", "_", raw)
    return f"r_{cleaned}" if cleaned and cleaned[0].isdigit() else cleaned


def get_tracked_ids(state_json: dict) -> set[str]:
    tracked = set()

    def walk_module(mod: dict):
        for res in mod.get("resources", []):
            vals = res.get("values", {})
            for key in ("id", "arn", "function_name", "bucket"):
                if vals.get(key):
                    tracked.add(str(vals[key]))
        for child in mod.get("child_modules", []):
            walk_module(child)

    root = state_json.get("values", {}).get("root_module")
    if root:
        walk_module(root)
    return tracked


def discover_unmanaged(region: str, tracked: set[str]) -> list[dict]:
    unmanaged = []
    ec2 = boto3.client("ec2", region_name=region)
    lam = boto3.client("lambda", region_name=region)

    # 1. EC2 Instances (running/stopped)
    for page in ec2.get_paginator("describe_instances").paginate():
        for res in page["Reservations"]:
            for inst in res["Instances"]:
                if inst["State"]["Name"] == "terminated":
                    continue
                iid = inst["InstanceId"]
                if iid not in tracked:
                    unmanaged.append({
                        "tf_type": "aws_instance",
                        "tf_name": sanitize_name(iid),
                        "import_id": iid,
                    })

    # 2. EBS Volumes
    for page in ec2.get_paginator("describe_volumes").paginate():
        for vol in page["Volumes"]:
            vid = vol["VolumeId"]
            if vid not in tracked:
                unmanaged.append({
                    "tf_type": "aws_ebs_volume",
                    "tf_name": sanitize_name(vid),
                    "import_id": vid,
                })

    # 3. Lambda Functions
    for page in lam.get_paginator("list_functions").paginate():
        for fn in page["Functions"]:
            fname = fn["FunctionName"]
            farn = fn["FunctionArn"]
            if fname not in tracked and farn not in tracked:
                unmanaged.append({
                    "tf_type": "aws_lambda_function",
                    "tf_name": sanitize_name(fname),
                    "import_id": fname,
                })

    return unmanaged


def main():
    region = sys.argv[1] if len(sys.argv) > 1 else "us-east-1"
    out_file = sys.argv[2] if len(sys.argv) > 2 else "imports.tf"

    raw_state = subprocess.check_output(["terraform", "show", "-json"], text=True)
    tracked = get_tracked_ids(json.loads(raw_state))
    unmanaged = discover_unmanaged(region, tracked)

    if not unmanaged:
        print("No unmanaged AWS resources detected.")
        return

    print(f"Found {len(unmanaged)} unmanaged resource(s) not in Terraform state:")
    blocks = []
    for item in unmanaged:
        print(f"  - {item['tf_type']}: {item['import_id']}")
        blocks.append(
            f'import {{\n'
            f'  to = {item["tf_type"]}.{item["tf_name"]}\n'
            f'  id = "{item["import_id"]}"\n'
            f'}}\n'
        )

    with open(out_file, "w", encoding="utf-8") as f:
        f.write("\n".join(blocks))
    print(f"Wrote {len(blocks)} import block(s) to {out_file}")


if __name__ == "__main__":
    main()