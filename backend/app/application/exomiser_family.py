"""What Exomiser gets for a family VCF: only the patient's variants, exactly the known samples, and their pedigree.

Exomiser needs a pedigree for a VCF with more than one sample, and one that names the same people as the VCF. Samples
that are not in the case's pedigree are therefore left out, and a family VCF without a recorded pedigree is
prioritized as the patient alone. A single-sample VCF is given to Exomiser unchanged.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from sqlalchemy import select

_RELATION_ROLE = {"MOTHER": "mother", "BIOLOGICAL_MOTHER": "mother", "FATHER": "father", "BIOLOGICAL_FATHER": "father"}


class FamilyInputError(RuntimeError):
    pass


def family_samples(db, case_id, proband_sample: str, vcf_samples: list[str]) -> list[dict]:
    """The pedigree members present in the VCF, patient first: sample, father, mother, sex and affected status."""
    from backend.app.infrastructure.db.models import PedigreeMember, PedigreeRelationship, Specimen

    members = db.scalars(select(PedigreeMember).where(PedigreeMember.case_id == case_id)).all()
    sample_of = {}
    for m in members:
        specimen = db.get(Specimen, m.specimen_id) if m.specimen_id else None
        sample = str(((specimen.metadata_json or {}) if specimen else {}).get("vcf_sample_name") or "").strip()
        if sample in vcf_samples:
            sample_of[m.id] = sample
    proband = next((m for m in members if sample_of.get(m.id) == proband_sample), None)
    parents: dict = {m.id: {} for m in members}
    by_id = {m.id: m for m in members}
    for link in db.scalars(select(PedigreeRelationship).where(PedigreeRelationship.case_id == case_id)).all():
        parent = by_id.get(link.parent_member_id)
        sex = str(parent.sex or "").upper() if parent else ""
        if sex in {"MALE", "FEMALE"} and link.child_member_id in parents:
            parents[link.child_member_id]["father" if sex == "MALE" else "mother"] = parent.id
    if proband is not None:
        # "Mother"/"Father" of the patient says the same as a drawn parent-child link.
        for m in members:
            role = _RELATION_ROLE.get(str(m.relationship_to_proband or "").strip().upper())
            if role:
                parents[proband.id].setdefault(role, m.id)
    rows = [{
        "sample": sample_of[m.id], "sex": str(m.sex or "").upper(), "affected": str(m.affected_status or "").upper(),
        "father": sample_of.get(parents[m.id].get("father")), "mother": sample_of.get(parents[m.id].get("mother")),
    } for m in members if m.id in sample_of]
    if proband is None:
        return []
    # The analysis is about the patient's disease: the patient is affected even when the status was left open.
    for row in rows:
        if row["sample"] == proband_sample and row["affected"] != "AFFECTED":
            row["affected"] = "AFFECTED"
    return sorted(rows, key=lambda r: r["sample"] != proband_sample)


def ped_lines(rows: list[dict]) -> str:
    sex = {"MALE": "1", "FEMALE": "2"}
    status = {"AFFECTED": "2", "UNAFFECTED": "1"}
    return "".join("\t".join(["FAMILY", r["sample"], r["father"] or "0", r["mother"] or "0", sex.get(r["sex"], "0"),
                              status.get(r["affected"], "0")]) + "\n" for r in rows)


def exomiser_input(db, case_id, vcf: Path, proband_sample: str, workdir: Path, bcftools: str) -> tuple[Path, Path | None]:
    from backend.app.domain.family_genotypes import vcf_samples

    present = vcf_samples(bcftools, str(vcf))
    if len(present) <= 1:
        return vcf, None
    rows = family_samples(db, case_id, proband_sample, present)
    samples = [r["sample"] for r in rows] or [proband_sample]
    out = workdir / "family.vcf.gz"
    subset = subprocess.Popen([bcftools, "view", "-s", ",".join(samples), "-Ou", str(vcf)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    kept = subprocess.run([bcftools, "view", "-i", 'GT[0]="alt"', "-Oz", "-o", str(out)], stdin=subset.stdout, capture_output=True)
    subset.stdout.close()
    error = subset.stderr.read().decode(errors="replace")
    if subset.wait() or kept.returncode:
        raise FamilyInputError(f"bcftools could not prepare the family VCF: {(error or kept.stderr.decode(errors='replace')).strip()[-400:]}")
    if len(samples) == 1:
        return out, None
    ped = workdir / "family.ped"
    ped.write_text(ped_lines(rows))
    return out, ped
