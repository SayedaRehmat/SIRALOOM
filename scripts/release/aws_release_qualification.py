#!/usr/bin/env python3
"""Release qualification: install the packaged SIRALOOM bundle on a clean AWS server.

Builds the release images from a source tarball on a short-lived EC2
instance, installs the customer bundle exactly as a laboratory would (offline
image load + unattended ``siraloomctl install``), runs the acceptance smoke test,
licensing, restart and backup checks, and uploads logs/results to a private S3
bucket. The instance terminates itself when finished (and in any case after a
hard time limit). Only needs EC2 and S3 permissions; no SSH or IAM roles.

    python3 scripts/release/aws_release_qualification.py --region ap-southeast-2
"""
from __future__ import annotations

import argparse
import io
import subprocess
import sys
import tarfile
import time
import uuid
from pathlib import Path

import boto3
from botocore.config import Config

ROOT = Path(__file__).resolve().parents[2]
VERSION = "1.0.0-rc1"

USER_DATA = r"""#!/bin/bash
set -uo pipefail
exec > /var/log/siraloom-test.log 2>&1
shutdown -h +{max_minutes}
put() {{ curl -sS -X PUT --upload-file "$1" "$2" >/dev/null || true; }}
( while true; do sleep 60; put /var/log/siraloom-test.log '{log_url}'; done ) &
finish() {{ put /var/log/siraloom-test.log '{log_url}'; put /root/results.txt '{results_url}'; sleep 5; shutdown -h now; }}
trap finish EXIT
step() {{ echo; echo "===== $(date -u +%H:%M:%S) $*"; }}
result() {{ echo "$*" | tee -a /root/results.txt; }}

step "host"; nproc; free -g; df -h /
step "install docker"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq && apt-get install -y -qq ca-certificates curl python3 >/dev/null
curl -fsSL https://get.docker.com | sh >/dev/null
docker version --format '{{{{.Server.Version}}}}' && docker compose version

step "fetch source"
mkdir -p /opt/src && curl -fsSL -o /root/source.tar.gz '{source_url}' && tar -xzf /root/source.tar.gz -C /opt/src || {{ result "FAIL  source download"; exit 1; }}
cd /opt/src

step "build release bundle"
SECONDS=0
if deploy/build-release.sh {version}; then result "PASS  release images and bundle built in ${{SECONDS}}s"; else result "FAIL  release build"; exit 1; fi
ls -la dist/

step "customer install from offline bundle"
mkdir -p /opt/customer && tar -xzf dist/siraloom-{version}.tar.gz -C /opt/customer
cd /opt/customer/siraloom-{version}
docker image prune -af >/dev/null 2>&1 || true
docker rmi $(docker images -q) >/dev/null 2>&1 || true
./siraloomctl load images/siraloom-images-{version}.tar.gz && result "PASS  offline image bundle loaded" || result "FAIL  offline image load"
SECONDS=0
if SIRALOOM_NONINTERACTIVE=1 INSTALL_ACCEPT_LICENSE=yes INSTALL_SITE_ADDRESS=localhost INSTALL_TLS=internal INSTALL_DATA_DIR=/srv/siraloom ./siraloomctl install; then
  result "PASS  unattended install reached readiness in ${{SECONDS}}s"
else
  result "FAIL  install"; docker compose ps; docker compose logs --tail=200; exit 1
fi
docker compose ps

step "doctor"
./siraloomctl doctor && result "PASS  siraloom doctor (license unlicensed is reported, not fatal before activation)" || result "INFO  doctor reports issues (expected: license not yet installed)"

step "acceptance smoke test"
./smoke-test.sh https://localhost /opt/src/tests/fixtures/vcf/callers/deepvariant_1_10_0_golden.vcf | tee /root/smoke.txt
grep -E '^(PASS|FAIL|INFO|SUMMARY)' /root/smoke.txt >> /root/results.txt
grep -q '^ANALYSIS_HTTP=402' /root/smoke.txt && result "PASS  unlicensed installation refuses new analyses (HTTP 402)" || result "FAIL  license enforcement before activation: $(grep ANALYSIS_HTTP /root/smoke.txt)"

step "licensing"
docker compose exec -T api siraloom license keygen --private-key-out /tmp/vendor.key | tee /root/keygen.txt
PUB=$(grep '^LICENSE_PUBLIC_KEY=' /root/keygen.txt | cut -d= -f2-)
INST=$(./siraloomctl installation-id)
docker compose exec -T api siraloom license issue --private-key /tmp/vendor.key --licensee "Release Qualification" --installation-id "$INST" --edition evaluation --days 2 --out /tmp/license.json >/dev/null
docker compose exec -T api cat /tmp/license.json > /root/license.json
sed -i "s|^LICENSE_PUBLIC_KEY=.*|LICENSE_PUBLIC_KEY=$PUB|" .env
./siraloomctl license install /root/license.json || true
docker compose up -d api >/dev/null 2>&1
for i in $(seq 1 40); do docker compose exec -T api siraloom license status >/root/lic.json 2>/dev/null && break; sleep 3; done
docker compose exec -T api siraloom license status >/root/lic.json 2>&1; grep -q '"status": "VALID"' /root/lic.json && result "PASS  signed license installed and verified offline" || result "FAIL  license status: $(cat /root/lic.json)"
for i in $(seq 1 60); do curl -skf https://localhost/api/v1/ready >/dev/null && break; sleep 3; done
[[ -f /tmp/siraloom-smoke.env ]] || {{ result "FAIL  smoke test produced no session; skipping dependent checks"; exit 1; }}
source /tmp/siraloom-smoke.env
code=$(curl -sk -o /root/analysis.json -w '%{{http_code}}' -H "Authorization: Bearer $SMOKE_TOKEN" -H 'Content-Type: application/json' -X POST https://localhost/api/v1/cases/$SMOKE_CASE/analyses -d "{{\"input_artifact_id\":\"$SMOKE_ARTIFACT\"}}")
[[ "$code" =~ ^[0-9]{{3}}$ && "$code" != "402" && "$code" -lt 500 ]] && result "PASS  licensed installation accepts analysis request (HTTP $code: $(head -c 200 /root/analysis.json))" || result "FAIL  still unlicensed"
./siraloomctl doctor && result "PASS  doctor fully green after licensing" || result "FAIL  doctor after licensing"

step "restart durability"
./siraloomctl restart >/dev/null && \
  [[ $(curl -sk -H "Authorization: Bearer $SMOKE_TOKEN" https://localhost/api/v1/cases/$SMOKE_CASE/artifacts | python3 -c 'import json,sys; print(json.load(sys.stdin)[0]["validation_status"])') == VALID ]] \
  && result "PASS  data and sessions survive full restart" || result "FAIL  restart durability"

step "backup"
./siraloomctl backup /root/backups && (cd /root/backups/siraloom-backup-* && sha256sum -c SHA256SUMS) && result "PASS  checksummed backup created and verified" || result "FAIL  backup"

step "security posture"
ports=$(docker compose ps --format '{{{{.Service}}}} {{{{.Publishers}}}}' | grep -v '^proxy' | grep -c '0.0.0.0' || true)
[[ "$ports" == "0" ]] && result "PASS  only the TLS proxy publishes ports" || result "FAIL  services exposing ports: $ports"
[[ $(stat -c %a .env) == 600 ]] && result "PASS  generated secrets file is mode 600" || result "FAIL  .env permissions"
docker compose exec -T api id -u | grep -q 10001 && result "PASS  API runs as non-root" || result "FAIL  API user"
step "done"
"""


def presign(s3, method, bucket, key, hours=4):
    return s3.generate_presigned_url(method, Params={"Bucket": bucket, "Key": key}, ExpiresIn=hours * 3600)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--region", default="ap-southeast-2")
    parser.add_argument("--instance-type", default="m7i-flex.large", help="Free-plan accounts allow only free-tier eligible types")
    parser.add_argument("--max-minutes", type=int, default=150)
    parser.add_argument("--spot", action="store_true", help="Use Spot capacity (some accounts deny it)")
    parser.add_argument("--keep-bucket", action="store_true")
    args = parser.parse_args()

    session = boto3.session.Session(region_name=args.region)
    # Presign against the regional endpoint: the global endpoint answers new
    # buckets with a 307 redirect that the instance's curl would not follow.
    s3 = session.client("s3", endpoint_url=f"https://s3.{args.region}.amazonaws.com",
                        config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}))
    ec2, ssm = session.client("ec2"), session.client("ssm")
    run_id = uuid.uuid4().hex[:10]
    bucket = f"siraloom-release-qualification-{run_id}"
    s3.create_bucket(Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": args.region})
    s3.put_public_access_block(Bucket=bucket, PublicAccessBlockConfiguration={
        "BlockPublicAcls": True, "IgnorePublicAcls": True, "BlockPublicPolicy": True, "RestrictPublicBuckets": True})

    archive = subprocess.run(["git", "archive", "--format=tar.gz", "HEAD"], cwd=ROOT, check=True, capture_output=True).stdout
    s3.put_object(Bucket=bucket, Key="source.tar.gz", Body=archive)
    print(f"bucket {bucket}: source {len(archive)/1e6:.1f} MB")

    user_data = USER_DATA.format(
        max_minutes=args.max_minutes, version=VERSION,
        source_url=presign(s3, "get_object", bucket, "source.tar.gz"),
        log_url=presign(s3, "put_object", bucket, "test.log"),
        results_url=presign(s3, "put_object", bucket, "results.txt"),
    )
    ami = ssm.get_parameter(Name="/aws/service/canonical/ubuntu/server/24.04/stable/current/amd64/hvm/ebs-gp3/ami-id")["Parameter"]["Value"]
    vpc = ec2.describe_vpcs(Filters=[{"Name": "isDefault", "Values": ["true"]}])["Vpcs"][0]["VpcId"]
    sg = ec2.create_security_group(GroupName=f"siraloom-qualification-{run_id}", Description="SIRALOOM release qualification (egress only)", VpcId=vpc)["GroupId"]
    tags = [{"Key": "Project", "Value": "SIRALOOM"}, {"Key": "Purpose", "Value": "release-qualification"}, {"Key": "RunId", "Value": run_id}]
    instance = ec2.run_instances(
        ImageId=ami, InstanceType=args.instance_type, MinCount=1, MaxCount=1, UserData=user_data,
        SecurityGroupIds=[sg], InstanceInitiatedShutdownBehavior="terminate",
        **({"InstanceMarketOptions": {"MarketType": "spot", "SpotOptions": {"SpotInstanceType": "one-time", "InstanceInterruptionBehavior": "terminate"}}} if args.spot else {}),
        BlockDeviceMappings=[{"DeviceName": "/dev/sda1", "Ebs": {"VolumeSize": 80, "VolumeType": "gp3", "DeleteOnTermination": True, "Encrypted": True}}],
        MetadataOptions={"HttpTokens": "required"},
        TagSpecifications=[{"ResourceType": "instance", "Tags": tags + [{"Key": "Name", "Value": f"siraloom-qualification-{run_id}"}]},
                           {"ResourceType": "volume", "Tags": tags}],
    )["Instances"][0]["InstanceId"]
    print(f"instance {instance} ({args.instance_type}, {'spot' if args.spot else 'on-demand'}) launched; security group {sg}")
    print(f"RUN_ID={run_id} BUCKET={bucket} INSTANCE={instance} SG={sg}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
