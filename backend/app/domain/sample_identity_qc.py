"""Sample identity QC from the case VCF: genetic sex check and trio Mendelian consistency.

Uses established BCFtools plugins shipped with the worker's pinned BCFtools:

* ``bcftools +guess-ploidy`` infers sex from chrX non-PAR genotypes (genotype
  likelihoods PL/GL when present, otherwise GT with an error model);
* ``bcftools +mendelian2`` counts Mendelian-consistent and inconsistent genotypes
  for a child/father/mother trio. A high inconsistency rate indicates a sample swap
  or that a stated parent is not the biological parent.

SIRALOOM records the tools' own numbers. Whether a result passes is a
laboratory policy (its validated thresholds); without a configured threshold the
trio result is returned for human review rather than auto-passed.
"""
from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

_SEX_GENOMES = {"GRCh38": "hg38", "GRCh37": "hg19"}


class SampleIdentityQCError(RuntimeError):
    pass


def _plugin_env() -> dict:
    env = dict(os.environ)
    if not env.get("BCFTOOLS_PLUGINS"):
        for candidate in ("/opt/conda/libexec/bcftools", "/opt/siraloom-bio/libexec/bcftools"):
            if Path(candidate).is_dir():
                env["BCFTOOLS_PLUGINS"] = candidate
                break
    return env


def _run(cmd: list[str], timeout: int = 1800) -> str:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=_plugin_env(), check=False)
    except FileNotFoundError as exc:
        raise SampleIdentityQCError("bcftools is not available in this worker") from exc
    except subprocess.TimeoutExpired as exc:
        raise SampleIdentityQCError(f"{cmd[1]} timed out") from exc
    if proc.returncode != 0:
        raise SampleIdentityQCError(f"{' '.join(cmd[:2])} failed: {(proc.stderr or proc.stdout)[-1500:]}")
    return proc.stdout


@dataclass(frozen=True)
class SexCall:
    sample: str
    predicted_sex: str  # "M" or "F" as reported by guess-ploidy
    score: float | None  # log P(haploid) - log P(diploid) per site: F < 0 < M
    sites: int


def parse_guess_ploidy(text: str) -> list[SexCall]:
    calls = []
    for line in text.splitlines():
        if not line.startswith("SEX\t"):
            continue
        fields = line.split("\t")
        if len(fields) >= 7:  # verbose: SEX sample sex logP(hap) logP(dip) nSites score
            calls.append(SexCall(fields[1], fields[2], float(fields[6]), int(fields[5])))
        elif len(fields) >= 3:
            calls.append(SexCall(fields[1], fields[2], None, 0))
    return calls


def run_sex_check(bcftools: str, vcf: str, *, genome_build: str, tag: str = "GT") -> list[SexCall]:
    genome = _SEX_GENOMES.get(genome_build)
    if genome is None:
        raise SampleIdentityQCError(f"Sex check does not support genome build {genome_build!r}")
    if tag not in {"GT", "PL", "GL"}:
        raise SampleIdentityQCError("tag must be GT, PL or GL")
    return parse_guess_ploidy(_run([bcftools, "+guess-ploidy", vcf, "-g", genome, "-t", tag, "-v"]))


def evaluate_sex(calls: list[SexCall], recorded: dict[str, str | None], *, min_sites: int = 1) -> list[dict]:
    """Compare inferred sex with the sex recorded for each sample (MALE/FEMALE/UNKNOWN)."""
    out = []
    for call in calls:
        expected = {"MALE": "M", "FEMALE": "F"}.get(str(recorded.get(call.sample) or "").upper())
        if call.sites < min_sites and call.score is not None:
            status = "INSUFFICIENT_DATA"
        elif expected is None:
            status = "NO_RECORDED_SEX"
        else:
            status = "CONSISTENT" if call.predicted_sex == expected else "DISCORDANT"
        out.append({"sample": call.sample, "inferred_sex": {"M": "MALE", "F": "FEMALE"}.get(call.predicted_sex, call.predicted_sex),
                    "recorded_sex": recorded.get(call.sample), "score": call.score, "x_sites": call.sites, "status": status})
    return out


@dataclass(frozen=True)
class TrioConsistency:
    child: str
    father: str
    mother: str
    consistent: int
    inconsistent: int

    @property
    def error_rate(self) -> float | None:
        total = self.consistent + self.inconsistent
        return round(self.inconsistent / total, 6) if total else None


def parse_mendelian2(text: str, child: str, father: str, mother: str) -> TrioConsistency:
    values: dict[str, int] = {}
    for line in text.splitlines():
        fields = line.split("\t")
        if len(fields) >= 2 and fields[0] in {"ngood", "nmerr"}:
            values[fields[0]] = int(fields[1])
    if "ngood" not in values or "nmerr" not in values:
        raise SampleIdentityQCError("bcftools +mendelian2 output did not contain ngood/nmerr counts")
    return TrioConsistency(child, father, mother, values["ngood"], values["nmerr"])


def run_trio_check(bcftools: str, vcf: str, *, child: str, father: str, mother: str) -> TrioConsistency:
    for name in (child, father, mother):
        if not name or "," in name:
            raise SampleIdentityQCError("Trio sample names must be non-empty and must not contain commas")
    # Autosomes only: sex-chromosome transmission rules differ and are covered by the sex check.
    autosomes = ",".join(f"chr{i}" for i in range(1, 23)) + "," + ",".join(str(i) for i in range(1, 23))
    text = _run([bcftools, "+mendelian2", vcf, "-t", autosomes, "-p", f"{child},{father},{mother}", "-m", "c"])
    return parse_mendelian2(text, child, father, mother)


def evaluate_trio(result: TrioConsistency, *, max_error_rate: float | None) -> dict:
    rate = result.error_rate
    if rate is None:
        status = "INSUFFICIENT_DATA"
    elif max_error_rate is None:
        status = "REQUIRES_REVIEW"
    else:
        status = "CONSISTENT" if rate <= max_error_rate else "INCONSISTENT"
    return {"child": result.child, "father": result.father, "mother": result.mother,
            "consistent_genotypes": result.consistent, "mendelian_errors": result.inconsistent,
            "error_rate": rate, "laboratory_max_error_rate": max_error_rate, "status": status}


SEX_METRIC = "SAMPLE_GENETIC_SEX_CHECK"
TRIO_METRIC = "TRIO_MENDELIAN_ERROR_RATE"


def _indexed_vcf(bcftools: str, vcf, temporary: list) -> str:
    """Return a bgzipped, indexed path for ``vcf`` (region-restricted bcftools plugins need an index).

    Uploaded VCFs are stored as delivered, usually without an index (and sometimes plain or
    gzip-compressed). The stored artifact is never modified: an indexed working copy is made in
    a temporary directory when the file has no index beside it.
    """
    import tempfile
    from pathlib import Path

    path = Path(vcf)
    if any(Path(f"{path}{ext}").is_file() for ext in (".tbi", ".csi")):
        return str(path)
    workdir = Path(tempfile.mkdtemp(prefix="siraloom-qc-"))
    copy = workdir / "input.vcf.gz"
    _run([bcftools, "view", "-Oz", "-o", str(copy), str(path)])
    _run([bcftools, "index", "-t", str(copy)])
    temporary.extend([copy, Path(f"{copy}.tbi"), workdir])
    return str(copy)


def run_for_analysis(db, analysis_id, *, max_trio_error_rate: float | None, actor_id: str | None = None) -> dict:
    """Worker-side: run sex and trio checks on the analysis VCF and record them as technical QC observations."""
    from uuid import uuid4

    from sqlalchemy import select

    from backend.app.config import settings
    from backend.app.infrastructure.db.models import (
        Analysis, Artifact, PedigreeMember, Specimen, TechnicalQCObservation,
    )
    from backend.app.workflows.variant import _materialize_artifact_for_worker

    analysis = db.get(Analysis, analysis_id)
    # The analysis records its input VCF in its configuration (Analysis has no input_artifact_id column).
    input_artifact_id = (analysis.configuration or {}).get("input_artifact_id") if analysis else None
    artifact = None
    if input_artifact_id:
        from uuid import UUID as _UUID
        artifact = db.get(Artifact, _UUID(str(input_artifact_id)))
    if artifact is None:
        raise SampleIdentityQCError("The analysis has no input VCF artifact")
    members = db.scalars(select(PedigreeMember).where(PedigreeMember.case_id == analysis.case_id)).all()
    sample_of: dict[str, str] = {}
    recorded: dict[str, str | None] = {}
    roles: dict[str, str] = {}
    for m in members:
        specimen = db.get(Specimen, m.specimen_id) if m.specimen_id else None
        sample = str(((specimen.metadata_json or {}) if specimen else {}).get("vcf_sample_name") or "")
        if not sample:
            continue
        sample_of[str(m.id)] = sample
        recorded[sample] = m.sex
        relation = "proband" if m.is_proband else str(m.relationship_to_proband or "").strip().lower()
        roles[relation] = sample
    if not recorded:
        specimen = db.get(Specimen, artifact.specimen_id) if artifact.specimen_id else None
        sample = str(((specimen.metadata_json or {}) if specimen else {}).get("vcf_sample_name") or "")
        if sample:
            recorded[sample] = None
    temporary: list = []
    try:
        bcftools = settings.bcftools_executable
        vcf = _indexed_vcf(bcftools, _materialize_artifact_for_worker(db, artifact, temporary), temporary)
        sex = evaluate_sex(run_sex_check(bcftools, vcf, genome_build=str(analysis.reference_build)), recorded)
        sex = [r for r in sex if r["sample"] in recorded] or sex
        trio = None
        if {"proband", "father", "mother"} <= set(roles):
            trio = evaluate_trio(
                run_trio_check(bcftools, vcf, child=roles["proband"], father=roles["father"], mother=roles["mother"]),
                max_error_rate=max_trio_error_rate,
            )
    finally:
        for path in temporary:
            try:
                if path.is_dir():
                    path.rmdir()
                else:
                    path.unlink(missing_ok=True)
            except OSError:
                pass
    version = _run([settings.bcftools_executable, "--version"]).splitlines()[0]
    for row in sex:
        db.add(TechnicalQCObservation(
            id=uuid4(), analysis_id=analysis.id, artifact_id=artifact.id, metric_name=SEX_METRIC,
            metric_value=row["score"], metric_unit="log-likelihood ratio per site", status=row["status"],
            source="bcftools +guess-ploidy", source_version=version, metadata_json=row,
        ))
    if trio is not None:
        db.add(TechnicalQCObservation(
            id=uuid4(), analysis_id=analysis.id, artifact_id=artifact.id, metric_name=TRIO_METRIC,
            metric_value=trio["error_rate"], metric_unit="fraction", status=trio["status"],
            source="bcftools +mendelian2", source_version=version, metadata_json=trio,
        ))
    db.commit()
    return {"analysis_id": str(analysis.id), "tool": version, "sex_check": sex, "trio_check": trio,
            "trio_check_skipped_reason": None if trio else "Proband, father and mother samples are not all mapped to the VCF"}
