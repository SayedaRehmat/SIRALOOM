#!/usr/bin/env bash
# Post-installation acceptance smoke test for a fresh SIRALOOM installation
# (built-in accounts). It creates a synthetic laboratory, administrator and case,
# uploads a synthetic VCF and checks worker validation. Never run it against an
# installation that holds real patient data.
#
#   ./smoke-test.sh https://localhost path/to/synthetic.vcf
set -uo pipefail
BASE="${1:?usage: smoke-test.sh <base-url> <synthetic.vcf>}"
VCF="${2:?usage: smoke-test.sh <base-url> <synthetic.vcf>}"
API="$BASE/api/v1"
CURL=(curl -sS -k --max-time 60)
PASS=0; FAIL=0
EMAIL="smoke-admin@siraloom.invalid"
PASSWORD="Smoke-Test-Passw0rd!"

ok() { echo "PASS  $1"; PASS=$((PASS+1)); }
bad() { echo "FAIL  $1 ${2:-}"; FAIL=$((FAIL+1)); }
json() { python3 -c "import sys,json; d=json.load(sys.stdin); print(eval(sys.argv[1], {}, {'d': d}))" "$1" 2>/dev/null; }

for _ in $(seq 1 60); do "${CURL[@]}" -o /dev/null "$API/platform" && break; sleep 3; done

platform=$("${CURL[@]}" "$API/platform")
[[ "$(echo "$platform" | json 'd["platform"]')" == "SIRALOOM" ]] && ok "platform descriptor served through TLS proxy" || bad "platform descriptor" "$platform"
[[ "$(echo "$platform" | json 'd["setup_required"]')" == "True" ]] && ok "fresh installation requires setup" || bad "setup_required" "$platform"

code=$("${CURL[@]}" -o /dev/null -w '%{http_code}' "$BASE/setup")
[[ "$code" == "200" ]] && ok "web setup page served" || bad "web setup page" "HTTP $code"

boot=$("${CURL[@]}" -X POST "$API/auth/local/bootstrap" -H 'Content-Type: application/json' \
  -d "{\"organization_name\":\"Smoke Test Laboratory\",\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\",\"display_name\":\"Smoke Admin\",\"accepted_terms\":\"$(echo "$platform" | json 'd.get("terms_version")')\"}")
[[ "$(echo "$boot" | json 'd["role"]')" == "organization_admin" ]] && ok "first laboratory and administrator created" || bad "bootstrap" "$boot"

again=$("${CURL[@]}" -o /dev/null -w '%{http_code}' -X POST "$API/auth/local/bootstrap" -H 'Content-Type: application/json' \
  -d '{"organization_name":"Second","email":"x@siraloom.invalid","password":"Another-Passw0rd!"}')
[[ "$again" == "403" ]] && ok "setup closes after first use" || bad "setup closes" "HTTP $again"

TOKEN=$("${CURL[@]}" -X POST "$API/auth/local/login" -H 'Content-Type: application/json' \
  -d "{\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}" | json 'd["access_token"]')
[[ -n "$TOKEN" && "$TOKEN" != "None" ]] && ok "built-in account sign-in" || bad "sign-in"
AUTH=(-H "Authorization: Bearer $TOKEN")

[[ "$("${CURL[@]}" -o /dev/null -w '%{http_code}' "$API/cases")" == "401" ]] && ok "unauthenticated API access rejected" || bad "unauthenticated rejection"
[[ "$("${CURL[@]}" "${AUTH[@]}" "$API/auth/session" | json 'd["role"]')" == "organization_admin" ]] && ok "session resolves organization role" || bad "session"

CASE=$("${CURL[@]}" "${AUTH[@]}" -X POST "$API/cases" -H 'Content-Type: application/json' \
  -d '{"case_identifier":"SMOKE-0001","language":"en","clinical_context":{"note":"synthetic smoke test"}}' | json 'd.get("case_id") or d.get("id")')
[[ -n "$CASE" && "$CASE" != "None" ]] && ok "case created" || bad "case creation"

# Accessioning: the specimen carries an explicit VCF sample mapping; SIRALOOM never infers it.
SAMPLE="$(grep -m1 '^#CHROM' "$VCF" | cut -f10)"
SPECIMEN=$("${CURL[@]}" "${AUTH[@]}" -X POST "$API/cases/$CASE/specimens" -H 'Content-Type: application/json' \
  -d "{\"specimen_identifier\":\"SMOKE-SPEC-1\",\"specimen_type\":\"blood\",\"vcf_sample_name\":\"$SAMPLE\"}" | json 'd["specimen_id"]')
[[ -n "$SPECIMEN" && "$SPECIMEN" != "None" ]] && ok "specimen accessioned with VCF sample mapping ($SAMPLE)" || bad "specimen accession"

upload=$("${CURL[@]}" "${AUTH[@]}" -X POST "$API/cases/$CASE/artifacts" -F "file=@$VCF;filename=smoke.vcf" -F genome_build=GRCh38 -F "specimen_id=$SPECIMEN")
ARTIFACT=$(echo "$upload" | json 'd["artifact_id"]')
[[ -n "$ARTIFACT" && "$ARTIFACT" != "None" ]] && ok "VCF uploaded with integrity hash $(echo "$upload" | json 'd["sha256"][:12]')" || bad "VCF upload" "$upload"

status=""
for _ in $(seq 1 60); do
  status=$("${CURL[@]}" "${AUTH[@]}" "$API/cases/$CASE/artifacts" | ARTIFACT="$ARTIFACT" python3 -c 'import json,os,sys; print(next((a["validation_status"] for a in json.load(sys.stdin) if a["artifact_id"]==os.environ["ARTIFACT"]), ""))' 2>/dev/null)
  [[ "$status" == "VALID" || "$status" == "INVALID" || "$status" == "FAILED" ]] && break
  sleep 3
done
[[ "$status" == "VALID" ]] && ok "scientific worker validated VCF with pinned BCFtools" || bad "worker VCF validation" "status=$status"

code=$("${CURL[@]}" -o /tmp/siraloom-smoke-analysis.json -w '%{http_code}' "${AUTH[@]}" -X POST "$API/cases/$CASE/analyses" \
  -H 'Content-Type: application/json' -d "{\"input_artifact_id\":\"$ARTIFACT\"}")
echo "INFO  analysis creation returned HTTP $code: $(head -c 300 /tmp/siraloom-smoke-analysis.json)"
echo "ANALYSIS_HTTP=$code"
echo "SMOKE_TOKEN=$TOKEN" > /tmp/siraloom-smoke.env
echo "SMOKE_CASE=$CASE" >> /tmp/siraloom-smoke.env
echo "SMOKE_ARTIFACT=$ARTIFACT" >> /tmp/siraloom-smoke.env

echo "SUMMARY passed=$PASS failed=$FAIL"
[[ $FAIL -eq 0 ]]
