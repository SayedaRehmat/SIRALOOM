"""Make ``backend/app/pharmacogenomics/cpic.json`` from the CPIC database: alleles with their function, phenotypes, and the advice for medicines.

    for t in drug gene_result gene gene_result_lookup allele guideline publication recommendation; do curl -sS -o cpic/$t.json https://api.cpicpgx.org/v1/$t; done
    python scripts/build_cpic.py --folder cpic --date 2026-12-27

CPIC (https://www.clinpgx.org/cpic) dedicates its curated content to the public domain (CC0 1.0). Its license page adds that the database
is "also bound by" the data usage policy of ClinPGx: https://github.com/cpicpgx/cpic-data/blob/master/LICENSE.md. The texts are kept word for word.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

TARGET = Path(__file__).resolve().parents[1] / "backend/app/pharmacogenomics/cpic.json"
# CFTR belongs to the analysis of disease genes; CPIC's advice on interferon (IFNL3) is no longer used in practice.
LEFT_OUT = {"CFTR", "IFNL3"}
WITHOUT_ADVICE = {"VKORC1", "CYP4F2"}        # warfarin: CPIC gives an algorithm, no advice by phenotype


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--date", required=True, help="the day of the download")
    parser.add_argument("--folder", required=True, type=Path, help="the downloaded tables")
    arguments = parser.parse_args()
    date = arguments.date

    def table(name: str) -> list[dict]:
        return json.loads((arguments.folder / f"{name}.json").read_text(encoding="utf-8"))

    drugs = {d["drugid"]: d["name"] for d in table("drug")}
    results = {r["id"]: r for r in table("gene_result")}
    genes: dict[str, dict] = {}
    rows, texts = [], {}

    def text(value) -> int:
        clean = " ".join(str("" if value in (None, "n/a") else value).split())
        return texts.setdefault(clean, len(texts))

    recommendations = [r for r in table("recommendation") if not set(r["lookupkey"]) & LEFT_OUT]
    wanted = {g for r in recommendations for g in r["lookupkey"]}
    for gene in table("gene"):
        if gene["symbol"] in wanted | WITHOUT_ADVICE:
            genes[gene["symbol"]] = {"method": gene["lookupmethod"], "alleles": {}, "phenotypes": []}
    for a in table("allele"):
        if a["genesymbol"] in genes:
            genes[a["genesymbol"]]["alleles"][a["name"].strip()] = [a["clinicalfunctionalstatus"], a["activityvalue"] if a["activityvalue"] != "n/a" else None]
    for row in table("gene_result_lookup"):
        result = results[row["phenotypeid"]]
        if result["genesymbol"] in genes:
            genes[result["genesymbol"]]["phenotypes"].append([row["lookupkey"], None if row["totalactivityscore"] in (None, "n/a") else row["totalactivityscore"], result["result"]])
    publications: dict[int, dict] = {}
    for p in table("publication"):
        if p["guidelineid"] and p["pmid"] and (p["year"] or 0) >= (publications.get(p["guidelineid"], {}).get("year") or 0):
            publications[p["guidelineid"]] = p
    guidelines = {}
    for g in table("guideline"):
        p = publications.get(g["id"])
        title = " ".join(str(g["name"]).split())
        guidelines[str(g["id"])] = {"name": title, "source": f"CPIC guideline {title}" + (f", {p['year']} (PMID {p['pmid']})" if p else "")}
    for r in recommendations:
        implications = r["implications"] if isinstance(r["implications"], str) else "; ".join(sorted({v for v in (r["implications"] or {}).values() if v and v != "n/a"}))
        row = [drugs[r["drugid"]], str(r["guidelineid"]), r["lookupkey"], (r["population"] or "general").strip(), r["classification"], text(r["drugrecommendation"]), text(implications)]
        if row not in rows:
            rows.append(row)
    rows.sort(key=lambda r: (r[0], json.dumps(r[2], sort_keys=True), r[3]))
    used = {r[1] for r in rows}
    data = {"date": date, "license": "CC0 1.0", "genes": dict(sorted(genes.items())), "guidelines": {k: v for k, v in guidelines.items() if k in used or "Warfarin" in v["name"]},
            "texts": list(texts), "recommendations": rows}
    lines = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace('"recommendations":[', '"recommendations":[\n').replace('],["', '],\n["')
    TARGET.write_text(lines + "\n", encoding="utf-8")
    print(f"{len(genes)} genes, {len(rows)} rows of advice, {len(texts)} texts, {TARGET.stat().st_size} bytes")


if __name__ == "__main__":
    main()
