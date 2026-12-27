#!/usr/bin/env bash
# All tests of the repository, on the program as it is delivered: compiled, inside its image, with the tools of that image.
#   scripts/release/test_delivered_program.sh siraloom/siraloom-worker:1.0.0
set -euo pipefail
IMAGE="${1:?usage: test_delivered_program.sh <image>}"; ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
docker run --rm -i ${DOCKER_RUN_OPTIONS:-} --user 0 -v "$ROOT:/repo:ro" --entrypoint bash "$IMAGE" -s <<'INSIDE'
set -euo pipefail
# First the image as a laboratory has it, without any file of the repository: every script the program loads is inside.
cd /app && python - <<'PY'
import importlib, re
from pathlib import Path
from backend.app.domain.data_sources import delivered_script
names = set()
for source in Path("/repo/backend/app").rglob("*.py"):
    names.update(re.findall(r'delivered_script\("([^"]+)"\)', source.read_text(encoding="utf-8")))
assert names, "no delivered script found in the source"
for name in sorted(names):
    delivered_script(name)
    print("PASS  delivered script", name)
PY
mkdir /work && cd /repo && tar -c --exclude=./.git --exclude=node_modules --exclude=./.venv --exclude=./backend --exclude=.next --exclude=./dist . | tar -x -C /work
cp -r /app/backend /work/backend && cd /work
/usr/local/bin/python -m pip install -q --disable-pip-version-check --root-user-action=ignore --target /tmp/tools --no-deps pytest==8.4.2 pytest-asyncio==0.26.0 pluggy==1.7.0 iniconfig==2.3.1 pygments==2.21.0
export PYTHONPATH=/tmp/tools HOME=/tmp SIRALOOM_RELEASE="" SIRALOOM_SOURCE_ROOT=/repo DATABASE_URL=sqlite+pysqlite:///:memory:
test -z "$(find backend/app -name '*.py' ! -name __init__.py)"
running=()
for k in 0 1 2; do
  ls tests/test_*.py tests/conformance/test_*.py | awk -v k=$k 'NR%3==k' > /tmp/list$k
  python -m pytest -q -p no:warnings -p no:cacheprovider --basetemp=/tmp/base$k $(cat /tmp/list$k) > /tmp/out$k 2>&1 & running+=($!)
done
failed=0; for p in "${running[@]}"; do wait "$p" || failed=1; done
grep -hE "^FAILED|^ERROR|^[0-9]+ (passed|failed)" /tmp/out? || tail -30 /tmp/out?
exit $failed
INSIDE
echo "PASS  all tests on the delivered program: $IMAGE"
