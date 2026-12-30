"""Make backend/app/gene_copies/cyp21a2.json from the tables 5 and 6 of the EMQN guideline (PMC7609334, CC BY 4.0).

    python scripts/build_cyp21a2_variants.py PMC7609334.xml

The XML comes from NCBI (efetch, db=pmc). Kept: variant, class (C1 to C5) and the forms of the disease. Where the tables give a
variant twice, the lower class counts.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import sys
from pathlib import Path

FORMS = ("NC", "SV", "SW")       # from mild to severe


def main(source: str) -> None:
    text = Path(source).read_text(encoding="utf-8")
    body = text[text.find("<body>"):]
    plain = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"</tr>", "\n", re.sub(r"</t[dh]>", " | ", body)))).replace("\xa0", " ")
    variants: dict[str, tuple[int, list[str]]] = {}
    for line in plain.splitlines():
        row = re.search(r"(C[1-5])(?:/C[1-5])?\s*\|\s*(c\.[^| ]+)\s*\|(.*)$", line)
        if not row:
            continue
        name = re.sub(r"(del|dup)(?:[ACGT]+|\d+)$", r"\1", row[2])      # HGVS: without the bases
        cell = next((c.strip() for c in row[3].split("|") if re.fullmatch(r"\s*(?:mild )?(?:SW|SV|NC|CL)[-/, ?SWVNCT]*", c)), "")
        forms = [f for f in FORMS if f in cell]
        before = variants.get(name)
        number = min(int(row[1][1]), before[0]) if before else int(row[1][1])
        variants[name] = (number, [f for f in FORMS if f in forms or (before and f in before[1])])
    out = {"source": "Baumgartner-Parzer et al. 2020, Eur J Hum Genet 28:1341-1367, tables 5 and 6", "doi": "10.1038/s41431-020-0653-5", "license": "CC BY 4.0",
           "transcript": "NM_000500.9", "sha256": hashlib.sha256(text.encode()).hexdigest()}
    lines = ",\n  ".join(f"{json.dumps(k)}: {json.dumps(list(v))}" for k, v in sorted(variants.items()))
    target = Path(__file__).resolve().parents[1] / "backend/app/gene_copies/cyp21a2.json"
    target.write_text(json.dumps(out, indent=1).removesuffix("\n}") + ',\n "variants": {\n  ' + lines + "\n }\n}\n", encoding="utf-8")
    print(len(variants), "variants")


if __name__ == "__main__":
    main(sys.argv[1])
