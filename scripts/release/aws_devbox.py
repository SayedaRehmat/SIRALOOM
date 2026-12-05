#!/usr/bin/env python3
"""Short-lived AWS validation workstation driven through S3 (no SSH, no IAM roles).

The instance polls a private S3 bucket through pre-signed URLs for numbered
command scripts, runs each one, and streams its output back. It terminates itself
after an idle period or a hard lifetime limit, so a forgotten box cannot keep
spending credits.

    python3 scripts/release/aws_devbox.py launch [--disk-gb 200]
    python3 scripts/release/aws_devbox.py run path/to/script.sh [--wait]
    python3 scripts/release/aws_devbox.py output <n>
    python3 scripts/release/aws_devbox.py status
    python3 scripts/release/aws_devbox.py terminate
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from pathlib import Path

import boto3
from botocore.config import Config

STATE = Path.home() / ".siraloom-devbox.json"
SLOTS = 1500
URL_TTL = 7 * 24 * 3600

AGENT = r"""#!/bin/bash
set -u
exec > /var/log/siraloom-agent.log 2>&1
shutdown -h +{max_minutes}
URLS=/root/urls.json
curl -fsSL -o $URLS '{urls_url}' || {{ sleep 30; curl -fsSL -o $URLS '{urls_url}'; }}
get_url() {{ python3 -c "import json,sys; print(json.load(open('$URLS'))[sys.argv[1]][int(sys.argv[2])-1])" "$1" "$2"; }}
i=1; idle=0
while true; do
  if curl -fsS -o /root/cmd.sh "$(get_url cmd $i)" 2>/dev/null; then
    idle=0; out=/root/out-$i.log; : > $out
    ( cd /root && timeout {cmd_timeout} bash /root/cmd.sh >> $out 2>&1; echo "__EXIT__ $?" >> $out ) &
    pid=$!
    while kill -0 $pid 2>/dev/null; do sleep 20; curl -sS -X PUT --upload-file $out "$(get_url out $i)" >/dev/null || true; done
    curl -sS -X PUT --upload-file $out "$(get_url out $i)" >/dev/null || true
    i=$((i+1))
  else
    sleep 15; idle=$((idle+15))
    [[ $idle -ge {idle_seconds} ]] && shutdown -h now
  fi
done
"""


def _load() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def _save(state: dict) -> None:
    STATE.write_text(json.dumps(state, indent=2))


def _clients(region):
    session = boto3.session.Session(region_name=region)
    s3 = session.client("s3", endpoint_url=f"https://s3.{region}.amazonaws.com",
                        config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}))
    return s3, session.client("ec2"), session.client("ssm")


def launch(args) -> int:
    state = _load()
    if state.get("instance"):
        print("A devbox is already recorded; terminate it first.", file=sys.stderr)
        return 1
    s3, ec2, ssm = _clients(args.region)
    run_id = uuid.uuid4().hex[:10]
    bucket = f"siraloom-devbox-{run_id}"
    s3.create_bucket(Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": args.region})
    s3.put_public_access_block(Bucket=bucket, PublicAccessBlockConfiguration={
        "BlockPublicAcls": True, "IgnorePublicAcls": True, "BlockPublicPolicy": True, "RestrictPublicBuckets": True})
    urls = {
        "cmd": [s3.generate_presigned_url("get_object", Params={"Bucket": bucket, "Key": f"cmd/{n:04d}.sh"}, ExpiresIn=URL_TTL) for n in range(1, SLOTS + 1)],
        "out": [s3.generate_presigned_url("put_object", Params={"Bucket": bucket, "Key": f"out/{n:04d}.log"}, ExpiresIn=URL_TTL) for n in range(1, SLOTS + 1)],
    }
    s3.put_object(Bucket=bucket, Key="urls.json", Body=json.dumps(urls).encode())
    user_data = AGENT.format(
        urls_url=s3.generate_presigned_url("get_object", Params={"Bucket": bucket, "Key": "urls.json"}, ExpiresIn=URL_TTL),
        max_minutes=args.max_hours * 60, cmd_timeout=args.cmd_timeout, idle_seconds=args.idle_hours * 3600,
    )
    ami = ssm.get_parameter(Name="/aws/service/canonical/ubuntu/server/24.04/stable/current/amd64/hvm/ebs-gp3/ami-id")["Parameter"]["Value"]
    vpc = ec2.describe_vpcs(Filters=[{"Name": "isDefault", "Values": ["true"]}])["Vpcs"][0]["VpcId"]
    sg = ec2.create_security_group(GroupName=f"siraloom-devbox-{run_id}", Description="SIRALOOM validation devbox (egress only)", VpcId=vpc)["GroupId"]
    tags = [{"Key": "Project", "Value": "SIRALOOM"}, {"Key": "Purpose", "Value": "validation-devbox"}, {"Key": "RunId", "Value": run_id}]
    instance = ec2.run_instances(
        ImageId=ami, InstanceType=args.instance_type, MinCount=1, MaxCount=1, UserData=user_data,
        SecurityGroupIds=[sg], InstanceInitiatedShutdownBehavior="terminate",
        BlockDeviceMappings=[{"DeviceName": "/dev/sda1", "Ebs": {"VolumeSize": args.disk_gb, "VolumeType": "gp3", "DeleteOnTermination": True, "Encrypted": True}}],
        MetadataOptions={"HttpTokens": "required"},
        TagSpecifications=[{"ResourceType": "instance", "Tags": tags + [{"Key": "Name", "Value": f"siraloom-devbox-{run_id}"}]},
                           {"ResourceType": "volume", "Tags": tags}],
    )["Instances"][0]["InstanceId"]
    _save({"region": args.region, "bucket": bucket, "instance": instance, "sg": sg, "next": 1})
    print(f"devbox {instance} launched ({args.instance_type}, {args.disk_gb} GB); bucket {bucket}")
    return 0


def run(args) -> int:
    state = _load()
    s3, _, _ = _clients(state["region"])
    n = state["next"]
    s3.put_object(Bucket=state["bucket"], Key=f"cmd/{n:04d}.sh", Body=Path(args.script).read_bytes())
    state["next"] = n + 1
    _save(state)
    print(f"queued command {n}")
    if args.wait:
        return _wait(s3, state, n, args.timeout)
    return 0


def _fetch(s3, state, n) -> str | None:
    try:
        return s3.get_object(Bucket=state["bucket"], Key=f"out/{n:04d}.log")["Body"].read().decode(errors="replace")
    except s3.exceptions.NoSuchKey:
        return None


def _wait(s3, state, n, timeout) -> int:
    deadline = time.time() + timeout
    while time.time() < deadline:
        text = _fetch(s3, state, n)
        if text and "__EXIT__" in text:
            print(text[-20000:])
            return int(text.rsplit("__EXIT__", 1)[1].split()[0])
        time.sleep(15)
    print(f"command {n} still running; use: output {n}")
    return 124


def output(args) -> int:
    state = _load()
    s3, _, _ = _clients(state["region"])
    text = _fetch(s3, state, args.n)
    print(text[-args.tail:] if text else "(no output yet)")
    return 0


def status(args) -> int:
    state = _load()
    if not state:
        print("no devbox")
        return 0
    _, ec2, _ = _clients(state["region"])
    inst = ec2.describe_instances(InstanceIds=[state["instance"]])["Reservations"][0]["Instances"][0]
    print(json.dumps({"instance": state["instance"], "state": inst["State"]["Name"], "launched": str(inst["LaunchTime"]), "next_command": state["next"]}, indent=2))
    return 0


def terminate(args) -> int:
    state = _load()
    if not state:
        return 0
    s3, ec2, _ = _clients(state["region"])
    ec2.terminate_instances(InstanceIds=[state["instance"]])
    ec2.get_waiter("instance_terminated").wait(InstanceIds=[state["instance"]])
    ec2.delete_security_group(GroupId=state["sg"])
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=state["bucket"]):
        objects = [{"Key": o["Key"]} for o in page.get("Contents", [])]
        if objects:
            s3.delete_objects(Bucket=state["bucket"], Delete={"Objects": objects})
    s3.delete_bucket(Bucket=state["bucket"])
    STATE.unlink()
    print("devbox terminated and cleaned up")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("launch")
    p.add_argument("--region", default="ap-southeast-2")
    p.add_argument("--instance-type", default="m7i-flex.large")
    p.add_argument("--disk-gb", type=int, default=200)
    p.add_argument("--max-hours", type=int, default=48)
    p.add_argument("--idle-hours", type=int, default=3)
    p.add_argument("--cmd-timeout", default="6h")
    p.set_defaults(func=launch)
    p = sub.add_parser("run")
    p.add_argument("script")
    p.add_argument("--wait", action="store_true")
    p.add_argument("--timeout", type=int, default=1800)
    p.set_defaults(func=run)
    p = sub.add_parser("output")
    p.add_argument("n", type=int)
    p.add_argument("--tail", type=int, default=6000)
    p.set_defaults(func=output)
    sub.add_parser("status").set_defaults(func=status)
    sub.add_parser("terminate").set_defaults(func=terminate)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
