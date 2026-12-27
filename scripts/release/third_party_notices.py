"""The programs of others inside the SIRALOOM package, with version and license (THIRD_PARTY_NOTICES.md).

    python scripts/release/third_party_notices.py --version 1.0.0 --image siraloom/siraloom-api:1.0.0 ... --out FILE

Read from the finished images, not from a list written by hand: what is really delivered is what is named. The license
texts stay inside the images (/usr/share/doc, *.dist-info, /opt/*/pkgs, node_modules) where their owners put them.
"""
from __future__ import annotations

import argparse
import json
import subprocess
from collections import defaultdict

PROBE = r"""
import json, pathlib, re, sys
out = []
try:
    import importlib.metadata as m
    for d in m.distributions():
        g = d.metadata
        text = (g.get("License-Expression") or "").strip() or "; ".join(c.split("::")[-1].strip() for c in g.get_all("Classifier") or [] if c.startswith("License ::")) or (g.get("License") or "").strip().split("\n")[0][:80]
        out.append(("Python", g["Name"], d.version, text))
except Exception as e: print(e, file=sys.stderr)
for meta in pathlib.Path("/opt").glob("*/conda-meta/*.json"):
    j = json.loads(meta.read_text()); out.append(("Conda / Bioconda", j["name"], j["version"], j.get("license") or ""))
status = pathlib.Path("/var/lib/dpkg/status")
if status.exists():
    for block in status.read_text(errors="replace").split("\n\n"):
        f = dict(re.findall(r"(?m)^(Package|Version): (.*)$", block))
        if f:
            c = pathlib.Path("/usr/share/doc", f["Package"], "copyright"); text = c.read_text(errors="replace") if c.exists() else ""
            out.append(("Debian", f["Package"], f["Version"], ", ".join(sorted(set(re.findall(r"(?m)^License: *(\S.*)$", text))))[:120] or ("see /usr/share/doc" if text else "")))
print(json.dumps(out))
"""
NODE = r"""
const fs=require("fs"),p=require("path"),out=[];const walk=d=>{for(const e of fs.readdirSync(d,{withFileTypes:true})){if(!e.isDirectory()&&!e.isSymbolicLink())continue;const f=p.join(d,e.name);if(e.name.startsWith("@")){walk(f);continue}
const j=p.join(f,"package.json");if(fs.existsSync(j)){try{const x=JSON.parse(fs.readFileSync(j));if(x.name&&x.version)out.push(["JavaScript",x.name,x.version,typeof x.license==="string"?x.license:JSON.stringify(x.license||x.licenses||"")])}catch{}}
const n=p.join(f,"node_modules");if(fs.existsSync(n))walk(n)}};if(fs.existsSync("/app/node_modules"))walk("/app/node_modules");console.log(JSON.stringify(out));
"""
APK = "cat /lib/apk/db/installed 2>/dev/null || true"
OWN = (("PostgreSQL 16", "PostgreSQL License"), ("Redis 7", "RSALv2 or SSPLv1 (used unchanged, as the internal queue)"), ("Caddy 2.11", "Apache-2.0"))
DATA = (("STRchive (https://strchive.org, doi:10.1186/s13073-025-01454-4): a part of the fields of 50 disease loci, unchanged values", "CC BY 4.0"),
        ("List of CYP21A2 variants of the EMQN guideline (doi:10.1038/s41431-020-0653-5): variant, class and form", "CC BY 4.0"),
        ("CPIC database (https://www.clinpgx.org/cpic): functions of alleles, phenotypes and advice, unchanged texts", "CC0 1.0"))


def run(image: str, *command: str) -> str:
    done = subprocess.run(["docker", "run", "--rm", "--network", "none", "--entrypoint", command[0], image, *command[1:]], capture_output=True, text=True)
    return done.stdout


def parts(image: str) -> list[tuple[str, str, str, str]]:
    rows: list = []
    for command in (("python", "-c", PROBE), ("node", "-e", NODE)):
        text = run(image, *command).strip()
        rows += [tuple(r) for r in json.loads(text)] if text.startswith("[") else []
    for block in run(image, "sh", "-c", APK).split("\n\n"):
        f = dict(line.split(":", 1) for line in block.splitlines() if ":" in line)
        if "P" in f:
            rows.append(("Alpine", f["P"], f.get("V", ""), f.get("L", "")))
    return rows


def document(version: str, images: dict[str, list]) -> str:
    found: dict[tuple, set[str]] = defaultdict(set)
    for image, rows in images.items():
        for kind, name, number, text in rows:
            if name.lower() != "siraloom":
                found[(kind, name, number, " ".join(text.replace("|", "/").split()) or "not stated by the package")].add(image.rsplit("/", 1)[-1].split(":")[0])
    lines = [f"# Programs of others in SIRALOOM {version}", "",
             "SIRALOOM contains and starts the open-source programs listed here. They belong to their authors and are used under their own licenses; "
             "the full license texts are inside the images. The source code of programs under the GPL, LGPL or AGPL is available from the project named, in "
             "the version listed, and on request from the vendor of SIRALOOM.", "",
             "Not delivered with SIRALOOM: Exomiser (AGPL-3.0; the laboratory installs it), and the data sources a laboratory installs (OMIM, HGMD, SpliceAI, CADD, gnomAD, "
             "ClinVar and others; see LICENSED_DATA.md).", ""]
    for kind in sorted({k[0] for k in found}):
        rows = sorted((k, v) for k, v in found.items() if k[0] == kind)
        lines += [f"## {kind} ({len(rows)})", "", "| Program | Version | License | Part of |", "|---|---|---|---|",
                  *(f"| {k[1]} | {k[2]} | {k[3]} | {', '.join(sorted(v))} |" for k, v in rows), ""]
    lines += ["## Services started as they are", "", "| Program | License |", "|---|---|", *(f"| {n} | {t} |" for n, t in OWN), ""]
    lines += ["## Data inside the program", "", "| Data | License |", "|---|---|", *(f"| {n} | {t} |" for n, t in DATA), ""]
    return "\n".join(lines)


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--version", required=True)
    a.add_argument("--image", action="append", required=True)
    a.add_argument("--out", required=True)
    args = a.parse_args()
    images = {image: parts(image) for image in args.image}
    empty = [image for image, rows in images.items() if len(rows) < 10]
    if empty:
        raise SystemExit(f"No list of programs could be read from {empty}")
    with open(args.out, "w", encoding="utf-8") as handle:
        handle.write(document(args.version, images))
    print({image: len(rows) for image, rows in images.items()})


if __name__ == "__main__":
    main()
