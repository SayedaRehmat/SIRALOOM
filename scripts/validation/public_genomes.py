"""Run the new analyses on the public DRAGEN re-analysis of the 1000 Genomes Project, and count what a reviewer would see.

The files belong to the Registry of Open Data of AWS (bucket ``1000genomes-dragen-v4-4-7``, license "TBD" on
https://registry.opendata.aws/ilmn-dragen-1kgp/). Ask before publishing results of them. Nothing is kept here.

    python scripts/validation/public_genomes.py --folder downloaded --kind medicines
    python scripts/validation/public_genomes.py --folder downloaded --kind chromosomes --pedigree 20130606_g1k_3202_samples_ped_population.txt

``--folder`` holds ``<sample>.targeted.json``, ``<sample>.ploidy.vcf.gz``, ``<sample>.repeats.vcf.gz``, ``<sample>.sv.vcf.gz`` and
``<sample>.cnv.vcf.gz``, downloaded for example with:

    S=HG00096; D=data/individuals/hg38-alt_masked.cnv.graph.hla.methyl_cg.rna-11-r5.0-2/$S
    curl -sO https://1000genomes-dragen-v4-4-7.s3.amazonaws.com/$D/$S.targeted.json
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend.app.chromosomes.interpret import interpret as chromosomes_meaning  # noqa: E402
from backend.app.chromosomes.results import parse as chromosomes_result  # noqa: E402
from backend.app.gene_copies.interpret import interpret as gene_copy_meaning  # noqa: E402
from backend.app.gene_copies.results import parse as gene_copy_result  # noqa: E402
from backend.app.pharmacogenomics.cpic import GENES  # noqa: E402
from backend.app.pharmacogenomics.interpret import interpret as medicine_meaning  # noqa: E402
from backend.app.pharmacogenomics.results import parse as medicine_result  # noqa: E402
from backend.app.repeats.calls import read_calls as repeat_calls  # noqa: E402
from backend.app.repeats.evaluate import CANDIDATES, evaluate as repeat_meaning  # noqa: E402

DUPLICATED = {"SMN1", "HBA", "CYP21A2", "GBA1"}      # PMS2 needs Paraphase, which DRAGEN does not run


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--folder", required=True, type=Path)
    parser.add_argument("--kind", required=True, choices=("medicines", "chromosomes", "duplicated-genes", "repeats"))
    parser.add_argument("--pedigree", type=Path, help="the file of the project with the recorded sex")
    a = parser.parse_args()
    sex = {}
    if a.pedigree:
        rows = [line.split() for line in a.pedigree.read_text(encoding="utf-8").splitlines()[1:]]
        sex = {row[1]: {"1": "MALE", "2": "FEMALE"}[row[4]] for row in rows if len(row) > 4}
    ends = {"medicines": ".targeted.json", "chromosomes": ".ploidy.vcf.gz", "duplicated-genes": ".targeted.json", "repeats": ".repeats.vcf.gz"}[a.kind]
    files = sorted(a.folder.glob(f"*{ends}"))
    said, errors, left_out, people = Counter(), Counter(), Counter(), 0
    for path in files:
        sample = path.name.split(".")[0]
        try:
            said.update(_one(a.kind, path, sample, sex.get(sample), left_out))
        except Exception as exc:      # noqa: BLE001 - every refusal is a result of this count
            errors[f"{type(exc).__name__}: {exc}".replace(sample, "<sample>")[:160]] += 1
            continue
        people += 1
    print(f"{people} of {len(files)} file(s) read")
    for text, number in errors.most_common(10):
        print(f"  refused {number}x: {text}")
    for key, number in said.most_common(40):
        print(f"  {key}: {number} ({number / max(people, 1):.3f} per person)")
    if left_out:
        print("  left out:", dict(left_out))


def _one(kind: str, path: Path, sample: str, sex: str | None, left_out: Counter) -> Counter:
    content = path.read_bytes()
    found: Counter = Counter()
    if kind == "medicines":
        result = medicine_result(content, filename=path.name, sample=sample, genes=set(GENES))
        meaning = medicine_meaning(result, set(GENES), recorded_sex=sex)
        found.update(f"{gene['gene']} {gene['category']}" for gene in meaning["genes"])
        found["medicines with special advice"] += len({c["medicine"] for c in meaning["change"]})
    elif kind == "chromosomes":
        counts = chromosomes_result(content, filename=path.name, sample=sample, sex_chromosomes=True)
        statements, findings = chromosomes_meaning(counts, recorded_sex=sex)
        found.update(f"{s.gene} {s.category}" for s in statements if s.category != "NORMAL")
        found["findings"] += len(findings)
    elif kind == "duplicated-genes":
        statements, findings = gene_copy_meaning(gene_copy_result(content, filename=path.name, sample=sample, genes=DUPLICATED))
        found.update(f"{s.gene} {s.category}" for s in statements)
        found["findings"] += len(findings)
    else:
        for call in repeat_calls(path, sample=sample, left_out=left_out):
            result = repeat_meaning(call)
            found[f"{result.category}"] += 1
            if result.category in CANDIDATES:
                found["to decide on"] += 1
    return found


if __name__ == "__main__":
    main()
