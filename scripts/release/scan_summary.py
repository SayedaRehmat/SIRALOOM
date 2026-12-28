"""Summary of the grype results of all images: scan_summary.py FOLDER VERSION. Ends with 1 when the release must wait."""
import json
import sys
from collections import Counter
from pathlib import Path

ORDER = ("Critical", "High", "Medium", "Low", "Negligible", "Unknown")
# Looked at one by one: why it cannot be used against SIRALOOM. An entry without a reason is not allowed.
ACCEPTED = json.loads((Path(__file__).parent / "accepted_findings.json").read_text())


def main() -> int:
    folder, version = Path(sys.argv[1]), sys.argv[2]
    print(f"# Security scan of SIRALOOM {version}\n\nEvery image of the package, checked with grype against the public lists of known weaknesses.\n")
    print("| Image | " + " | ".join(ORDER[:4]) + " | with an update available (critical, high) |\n|---|" + "---|" * 5)
    waiting, listed = {}, {}
    files = sorted(folder.glob("*.json"))
    if not files:
        raise SystemExit("nothing was scanned")
    for path in files:
        matches = json.loads(path.read_text())["matches"]
        unique = {(m["vulnerability"]["id"], m["artifact"]["name"], m["artifact"]["version"]): m for m in matches}
        count = Counter(m["vulnerability"]["severity"] for m in unique.values())
        fixable = Counter()
        for (cve, name, number), m in unique.items():
            severity, fix = m["vulnerability"]["severity"], m["vulnerability"]["fix"]
            if severity in ORDER[:2]:
                key = (severity, cve, name, number, ", ".join(fix.get("versions") or []) or "none yet", m["artifact"].get("locations", [{}])[0].get("path", ""))
                listed.setdefault(key, set()).add(path.stem)
                if fix.get("state") == "fixed":
                    fixable[severity] += 1
                    if severity == "Critical" and cve not in ACCEPTED:
                        waiting[key] = path.stem
        print(f"| {path.stem} | " + " | ".join(str(count[s]) for s in ORDER[:4]) + f" | {fixable['Critical']}, {fixable['High']} |")
    distinct = {key[1] for key in listed}
    print(f"\n{len(distinct)} different critical and high weaknesses. One weakness is listed for every program part that carries it. "
          f"{sum(cve in ACCEPTED for cve in distinct)} were looked at one by one and cannot be used against SIRALOOM (last column).")
    print("\n## Critical and high\n\n| Severity | Number | Program | Version | Update | Image | Judgment |\n|---|---|---|---|---|---|---|")
    for key, images in sorted(listed.items(), key=lambda i: (ORDER.index(i[0][0]), i[0][4] == "none yet", i[0][2])):
        severity, cve, name, number, fix, _ = key
        print(f"| {severity} | {cve} | {name} | {number} | {fix} | {', '.join(sorted(images))} | {ACCEPTED.get(cve, '')} |")
    if waiting:
        print(f"\n**The release must wait: {len(waiting)} critical weaknesses have an update that is not installed.**")
    return 1 if waiting else 0


if __name__ == "__main__":
    sys.exit(main())
