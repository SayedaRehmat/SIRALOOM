#!/usr/bin/env bash
# Register Exomiser (Monarch Initiative, AGPL-3.0, run unmodified as a separate process) and its data release
# as the laboratory's phenotype-prioritisation resource, through register -> stage -> qualify -> approve -> activate.
#
# Prerequisite (downloads, about 37 GB): Eclipse Temurin JDK 21 in $E/jdk, the exomiser-cli distribution in
# $E/cli, and the data release (<release>_hg38, <release>_phenotype) in $E/data, where
# E=/srv/siraloom/references/exomiser (mounted read-only in the worker as /data/references/exomiser).
#
#     sudo bash scripts/validation/aws_lab_exomiser.sh 15.1.0 2512
set -euo pipefail
CLI_VERSION="${1:?Exomiser CLI version, e.g. 15.1.0}"
DATA="${2:?data release, e.g. 2512}"
SRC="$(cd "$(dirname "$0")/../.." && pwd)"
E=/srv/siraloom/references/exomiser
JAR="$E/cli/exomiser-cli-$CLI_VERSION/exomiser-cli-$CLI_VERSION.jar"
for need in "$E/jdk/bin/java" "$JAR" "$E/data/${DATA}_hg38" "$E/data/${DATA}_phenotype"; do
  [ -e "$need" ] || { echo "missing $need"; exit 1; }
done
JAR_SHA=$(sha256sum "$JAR" | cut -d' ' -f1)
ORG=$(python3 -c "import json; print(json.load(open('/root/onboarding-state.json'))['organization_id'])")
mkdir -p /root/specs
python3 - "$ORG" "$CLI_VERSION" "$DATA" "$JAR_SHA" <<'PY'
import json, sys
org, cli, data, jar_sha = sys.argv[1:5]
c = "/data/references/exomiser"
loc = f"/data/siraloom/resource-cache/{org}/EXOMISER/{cli}-{data}/exomiser-cli-{cli}.jar"
json.dump({"key": "exomiser", "qualification_version": "siraloom-lab-validation-2026-12-r5", "register": {
    "name": f"Exomiser {cli} with data release {data}", "provider": "EXOMISER",
    "resource_type": "PHENOTYPE_PRIORITISATION", "version": f"{cli}-{data}", "genome_build": "GRCh38",
    "access_method": "LOCAL", "checksum": jar_sha, "location": loc, "status": "CANDIDATE",
    "metadata": {
        "source_contract": {
            "publisher": "Monarch Initiative (Exomiser)", "canonical_source_url": "https://github.com/exomiser/Exomiser",
            "artifact_url": f"https://github.com/exomiser/Exomiser/releases/tag/{cli}",
            "release_identity": f"{cli}-{data}", "access_mode": "LOCAL_ONLY", "license_status": "NOT_REQUIRED",
            "license_url": "https://github.com/exomiser/Exomiser/blob/master/LICENSE",
            "checksum_status": "LABORATORY_DERIVED",
            "authority_evidence_url": "https://data.monarchinitiative.org/exomiser/data/index.html",
            "derivation": {"parent_release": f"exomiser-cli-{cli}-distribution.zip; {data}_hg38.zip; {data}_phenotype.zip",
                           "parent_artifacts": [{"url": f"https://github.com/exomiser/Exomiser/releases/tag/{cli}"},
                                                {"url": f"https://data.monarchinitiative.org/exomiser/data/{data}_hg38.zip"},
                                                {"url": f"https://data.monarchinitiative.org/exomiser/data/{data}_phenotype.zip"}],
                           "method": "unzipped unmodified; the CLI jar is the staged artifact, the data release is pinned by version",
                           "tools": {"unzip": "6.0"}, "derived_sha256": jar_sha, "scope": "complete release"}},
        "execution": {"provider_id": "EXOMISER", "provider_version": cli, "access_method": "LOCAL", "location": loc,
                      "dataset": f"Exomiser data {data}",
                      "toolchain": {"java_binary": f"{c}/jdk/bin/java",
                                    "jar": f"{c}/cli/exomiser-cli-{cli}/exomiser-cli-{cli}.jar", "jar_sha256": jar_sha,
                                    "data_directory": f"{c}/data", "exomiser_version": cli,
                                    "genome_data_version": data, "phenotype_data_version": data,
                                    "assembly": "GRCh38", "max_heap": "12g"}}}},
    "staging": {"source_uri": f"{c}/cli/exomiser-cli-{cli}/exomiser-cli-{cli}.jar", "expected_sha256": jar_sha}},
    open("/root/specs/exomiser.json", "w"))
PY
cd "$SRC"
python3 scripts/validation/lab_onboarding.py --base https://localhost resource /root/specs/exomiser.json 2>&1 | tail -15
