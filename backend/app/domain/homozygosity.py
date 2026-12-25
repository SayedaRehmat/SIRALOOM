"""Long stretches in which both copies of a chromosome are identical (runs of homozygosity).

They show that the parents are related, which points to recessive disease and to the genes inside the stretches, and a
single chromosome that is identical by itself can mean that both copies came from one parent (uniparental disomy). Every
array laboratory reports them; the variant file holds the same information. Measured with ``bcftools roh`` (Narasimhan et
al., Bioinformatics 2016;32:1749) from the patient's autosomal SNVs. It is information for the reviewer, never a verdict.
"""
from __future__ import annotations

from typing import Any

METRIC = "RUNS_OF_HOMOZYGOSITY"
AUTOSOMES_MB = 2875.0              # length of chromosomes 1 to 22 in GRCh38
MIN_LENGTH = 3_000_000             # shorter stretches are common in every population
MIN_MARKERS = 50                   # an exome has gaps of millions of bases without a single variant
MIN_PER_MB = 5                     # variants for each million bases, so that a gap is not taken for a stretch
MIN_SITES = 5_000                  # fewer variants in the file: nothing can be said
MIN_CHROMOSOMES = 18                # with at least 50 variants each
ONE_CHROMOSOME_MB = 20.0
IMPRINTED = {"6", "7", "11", "14", "15", "20"}


def parse_regions(text: str) -> list[dict[str, Any]]:
    """``RG`` lines of bcftools roh: sample, chromosome, start, end, length, markers, quality."""
    found = []
    for line in text.splitlines():
        if not line.startswith("RG\t"):
            continue
        _, _, chromosome, start, end, length, markers, *_ = line.split("\t")
        name = chromosome.removeprefix("chr")
        if name.isdigit() and int(length) >= MIN_LENGTH and int(markers) >= max(MIN_MARKERS, MIN_PER_MB * int(length) / 1e6):
            found.append({"chromosome": name, "start": int(start), "end": int(end), "markers": int(markers)})
    return found


def summary(regions: list[dict[str, Any]], *, sample: str, sites: int, chromosomes: int = 22) -> dict[str, Any]:
    if sites < MIN_SITES:
        return {"sample": sample, "status": "INSUFFICIENT_DATA", "sites": sites, "regions": [], "message":
                f"The file has only {sites} suitable variants, fewer than the {MIN_SITES} needed to look for identical stretches."}
    if chromosomes < MIN_CHROMOSOMES:   # a panel or a part of a genome: its stretches are real, a percentage would not be
        return {"sample": sample, "status": "INSUFFICIENT_DATA", "sites": sites, "regions": regions, "message":
                f"The file covers only {chromosomes} of 22 chromosomes: identical stretches are listed, but they cannot show whether the parents are related."}
    size: dict[str, float] = {}
    for region in regions:
        size[region["chromosome"]] = size.get(region["chromosome"], 0.0) + (region["end"] - region["start"]) / 1e6
    total = sum(size.values())
    percent = 100 * total / AUTOSOMES_MB
    largest = max(size, key=lambda c: size[c]) if size else None
    alone = largest is not None and size[largest] >= ONE_CHROMOSOME_MB and size[largest] >= 0.8 * total
    if alone:
        message = (f"Identical stretches are almost only on chromosome {largest} ({size[largest]:.0f} million bases): both copies may come from "
                   "one parent (uniparental disomy)." + (" This chromosome carries imprinted genes." if largest in IMPRINTED else ""))
    elif percent >= 1.5:
        message = (f"{percent:.1f}% of the genome is identical on both copies ({total:.0f} million bases). Children of first cousins have about "
                   "6%, of second cousins about 1.5%: look at recessive disease genes in these stretches first.")
    else:
        message = f"{percent:.1f}% of the genome is identical on both copies: no sign that the parents are related."
    return {"sample": sample, "status": "MEASURED", "sites": sites, "percent": round(percent, 2), "total_mb": round(total, 1),
            "one_chromosome": largest if alone else None, "regions": regions, "message": message}


def measure(run, bcftools: str, vcf: str, sample: str) -> dict[str, Any]:
    """``run`` executes a command and returns its output (sample_identity_qc._run). ``vcf`` has an index.

    One chromosome at a time: bcftools roh 1.25 ends with a memory fault when it goes over the change of chromosome.
    """
    regions, sites, chromosomes = [], 0, 0
    for line in run([bcftools, "index", "--stats", vcf]).splitlines():
        contig = line.split("\t")[0]
        if not contig.removeprefix("chr").isdigit():
            continue
        text = run([bcftools, "roh", "-G30", "--AF-dflt", "0.4", "-I", "-O", "sr", "-s", sample, "-r", contig,
                    "--include", 'FILTER="PASS" || FILTER="."', vcf])
        here = sum(1 for row in text.splitlines() if row.startswith("ST\t"))
        sites, chromosomes = sites + here, chromosomes + (here >= MIN_MARKERS)
        regions += parse_regions(text)
    return summary(regions, sample=sample, sites=sites, chromosomes=chromosomes)


def stretch_note(regions: list[dict[str, Any]], chromosome: object, position: object) -> str | None:
    name = str(chromosome or "").removeprefix("chr")
    for region in regions:
        if region["chromosome"] == name and region["start"] <= int(position or 0) <= region["end"]:
            return f"In a stretch of {(region['end'] - region['start']) / 1e6:.0f} million bases in which both copies are identical"
    return None


def patient_stretches(db, analysis_id) -> list[dict[str, Any]]:
    """The newest measurement of the patient's own sample."""
    from sqlalchemy import select

    from backend.app.infrastructure.db.models import TechnicalQCObservation

    rows = db.scalars(select(TechnicalQCObservation.metadata_json).where(
        TechnicalQCObservation.analysis_id == analysis_id, TechnicalQCObservation.metric_name == METRIC,
    ).order_by(TechnicalQCObservation.created_at.desc())).all()
    return next(((row or {}).get("regions") or [] for row in rows if (row or {}).get("patient")), [])
