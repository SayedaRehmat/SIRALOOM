"""Downloads and unpacks a package that the release workflow stored: fetch_package.py VERSION FOLDER (uses gh)."""
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

version, folder = sys.argv[1], Path(sys.argv[2])
repository = os.environ["GITHUB_REPOSITORY"]
folder.mkdir(parents=True, exist_ok=True)
stored = subprocess.run(["gh", "release", "download", f"v{version}", "--repo", repository, "--dir", str(folder), "--pattern", f"siraloom-{version}.tar.gz*"], capture_output=True)
if stored.returncode:   # packages before rc88 were kept as files of the workflow
    found = json.loads(subprocess.run(["gh", "api", f"repos/{repository}/actions/artifacts?name=siraloom-{version}&per_page=5"], check=True, capture_output=True).stdout)["artifacts"]
    artifact = next((a for a in found if not a["expired"]), None)
    if artifact is None:
        raise SystemExit(f"The package {version} is not stored any more.")
    archive = folder / f"siraloom-{version}.zip"
    with archive.open("wb") as out:
        subprocess.run(["gh", "api", f"repos/{repository}/actions/artifacts/{artifact['id']}/zip"], check=True, stdout=out)
    with zipfile.ZipFile(archive) as packed:
        packed.extractall(folder)
    archive.unlink()
package = folder / f"siraloom-{version}.tar.gz"
subprocess.run(["sha256sum", "-c", f"{package.name}.sha256"], check=True, cwd=folder)
subprocess.run(["tar", "-xzf", str(package), "-C", str(folder)], check=True)
package.unlink()
