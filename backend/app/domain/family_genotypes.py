"""Family genotypes from a joint-called (multi-sample) VCF.

A laboratory analyzing a trio or family receives one joint-called VCF holding every relative's
genotype. Interpretation software then shows, for each of the proband's variants, what the mother,
father and other relatives carry, which drives de novo detection, compound-heterozygote phasing,
segregation (PP1/BS4) and parental origin. Entering those genotypes by hand, variant by variant, is
not how laboratories work.

This module reads the analysis's normalized VCF with ``bcftools query`` and records each pedigree
member's genotype (with DP, GQ and AD as called) as a segregation observation with source
``VCF_JOINT_CALL``. Observations a reviewer entered by hand are never overwritten.
"""
from __future__ import annotations

import re
import subprocess
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from uuid import UUID, uuid4

from backend.app.domain.variant_identity import canonical_key, stable_variant_uuid

SOURCE = "VCF_JOINT_CALL"
_BATCH = 5000


class FamilyGenotypeError(RuntimeError):
    pass


@dataclass(frozen=True)
class SampleGenotype:
    variant_id: UUID
    sample: str
    genotype: str | None
    depth: int | None
    genotype_quality: int | None
    allele_depths: str | None
    position: tuple[str, str] = ("", "")
    in_file: str | None = None      # the genotype before the alleles of the record were separated, where it says more


def _value(text: str) -> str | None:
    text = text.strip()
    return None if text in {"", "."} else text


def _int(text: str) -> int | None:
    value = _value(text)
    try:
        return int(value) if value is not None else None
    except ValueError:
        return None


def vcf_samples(bcftools: str, vcf_path: str) -> list[str]:
    result = subprocess.run([bcftools, "query", "-l", vcf_path], capture_output=True, text=True, timeout=600)
    if result.returncode != 0:
        raise FamilyGenotypeError(f"bcftools could not list VCF samples: {result.stderr.strip()[:300]}")
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def is_merged_file(bcftools: str, vcf_path: str) -> bool:
    """True when single-sample VCFs were put side by side with ``bcftools merge`` instead of being called together.

    In such a file a relative without a record at a site was not examined there; that is not a reference genotype.
    Merging gVCFs (``-g``/``--gvcf``) keeps the reference blocks, so it is not reported.
    """
    result = subprocess.run([bcftools, "view", "-h", vcf_path], capture_output=True, text=True, timeout=600)
    if result.returncode != 0:
        raise FamilyGenotypeError(f"bcftools could not read the VCF header: {result.stderr.strip()[:300]}")
    commands = [line.split("=", 1)[1].split("; Date=")[0].split() for line in result.stdout.splitlines()
                if line.startswith("##bcftools_mergeCommand=")]
    return any(not any(re.match(r"--gvcf|-[a-z0-9]*g", word) for word in command) for command in commands)


def _filled_in(call: SampleGenotype) -> bool:
    """A 0/0 that ``bcftools merge -0`` wrote for a sample without any data at the site."""
    return (call.genotype or "").replace("|", "/") in {"0/0", "0"} and call.depth is None \
        and call.genotype_quality is None and call.allele_depths is None


def for_this_allele(genotype: str, source: str) -> str:
    """A point in a separated record has two meanings, and only the genotype of the file (`source`) tells which.

    ``0/2`` or ``2/2`` in the file: the person was read completely and has another allele there, so not this one (0).
    ``./0`` in the file: one copy was not read. Without this allele on the other copy nothing is known about it."""
    if "." not in genotype or source in {"", "."}:
        return genotype
    if "." not in source:
        return genotype.replace(".", "0")
    alleles = genotype.replace("|", "/").split("/")
    return genotype if any(a not in {"0", "."} for a in alleles) else "./."


def read_family_genotypes(bcftools: str, vcf_path: str, samples: list[str], genome_build: str):
    """Yield every listed sample's call at every record, keyed by SIRALOOM's canonical variant id."""
    if not samples:
        return
    # Not every caller writes GQ or AD: a field the header does not define is read as missing.
    fmt = "%CHROM\t%POS\t%REF\t%ALT[\t%GT\t%DP\t%GQ\t%AD\t%SIRALOOM_SOURCE_GT]\n"
    proc = subprocess.Popen(
        [bcftools, "query", "--allow-undef-tags", "-s", ",".join(samples), "-f", fmt, vcf_path],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    assert proc.stdout is not None
    try:
        for line in proc.stdout:
            fields = line.rstrip("\n").split("\t")
            chrom, pos, ref, alt = fields[:4]
            if "," in alt or alt in {".", "*"} or alt.startswith("<"):
                continue  # normalized records are biallelic; spanning/symbolic alleles are not interpreted
            variant_id = stable_variant_uuid(canonical_key(genome_build, chrom, int(pos), ref, alt))
            calls = fields[4:]
            for index, sample in enumerate(samples):
                gt, dp, gq, ad, source = (calls[index * 5: index * 5 + 5] + ["."] * 5)[:5]
                genotype = for_this_allele(gt, source)
                yield SampleGenotype(variant_id, sample, _value(genotype), _int(dp), _int(gq), _value(ad), (chrom, pos),
                                     source if genotype != gt else None)
    finally:
        proc.stdout.close()
        stderr = proc.stderr.read() if proc.stderr else ""
        if proc.wait() != 0:
            raise FamilyGenotypeError(f"bcftools query failed: {stderr.strip()[:300]}")


def _informative(call: SampleGenotype) -> int:
    alleles = [a for a in (call.genotype or "").replace("|", "/").split("/") if a]
    called = [a for a in alleles if a != "."]
    if any(a != "0" for a in called):
        return 3
    return 0 if not called else 2 if len(called) == len(alleles) else 1


def one_call_per_allele(calls: Iterable[SampleGenotype]) -> Iterator[tuple[SampleGenotype, list[str]]]:
    """One call per allele and sample, with the genotypes of every record when the file lists the allele more than once.

    Merged family files repeat an allele (once beside another ALT, once alone), each sample called in one of the
    records: the call that carries the allele wins, then a complete call, then a partial one.
    """
    window: dict[tuple[UUID, str], list[SampleGenotype]] = {}
    position = None
    for call in calls:
        if position is not None and call.position != position:
            yield from _best(window)
            window = {}
        position = call.position
        window.setdefault((call.variant_id, call.sample), []).append(call)
    yield from _best(window)


def _best(window):
    for same in window.values():
        yield max(same, key=_informative), [c.genotype or "." for c in same] if len(same) > 1 else []


def import_family_genotypes(db, analysis_id: UUID, *, actor_id: str | None = None) -> dict:
    """Record every mapped relative's genotype for the analysis's variants (worker side)."""
    from sqlalchemy import delete, select

    from backend.app.config import settings
    from backend.app.domain.vcf import _zygosity
    from backend.app.infrastructure.db.models import (
        Analysis, Annotation, Artifact, PedigreeMember, SegregationObservation, Specimen,
    )
    from backend.app.workflows.variant import _materialize_artifact_for_worker

    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        raise FamilyGenotypeError("Analysis not found")
    artifact = db.scalars(select(Artifact).where(
        Artifact.analysis_id == analysis.id, Artifact.artifact_type == "NORMALIZED_VCF",
    ).order_by(Artifact.created_at.desc())).first()
    if artifact is None:
        raise FamilyGenotypeError("The analysis has no normalized VCF yet; run the analysis first")

    members: dict[str, PedigreeMember] = {}
    for member in db.scalars(select(PedigreeMember).where(PedigreeMember.case_id == analysis.case_id)).all():
        specimen = db.get(Specimen, member.specimen_id) if member.specimen_id else None
        sample = str(((specimen.metadata_json or {}) if specimen else {}).get("vcf_sample_name") or "").strip()
        if sample:
            members[sample] = member
    if not members:
        raise FamilyGenotypeError("No pedigree member is linked to a specimen with a VCF sample name")

    from backend.app.application.triage import large_analysis_selection

    # A genome has millions of variants: relatives' genotypes are kept for those that can reach a tier, as triage does.
    selection = large_analysis_selection(db, analysis.id)
    analysis_variants = selection if selection is not None else set(db.scalars(
        select(Annotation.variant_id).where(Annotation.analysis_id == analysis.id).distinct()
    ).all())
    reviewed = {
        (row.variant_id, row.pedigree_member_id)
        for row in db.scalars(select(SegregationObservation).where(
            SegregationObservation.analysis_id == analysis.id, SegregationObservation.source != SOURCE,
        )).all()
    }

    temporary: list = []
    try:
        vcf = str(_materialize_artifact_for_worker(db, artifact, temporary))
        bcftools = settings.bcftools_executable
        present = set(vcf_samples(bcftools, vcf))
        merged = is_merged_file(bcftools, vcf)
        missing = sorted(set(members) - present)
        missing_members = sorted(members[s].member_identifier for s in missing)
        samples = sorted(s for s in members if s in present)
        if not samples:
            raise FamilyGenotypeError(f"None of the pedigree's VCF sample names are in the VCF (missing: {missing})")

        db.execute(delete(SegregationObservation).where(
            SegregationObservation.analysis_id == analysis.id, SegregationObservation.source == SOURCE,
        ))
        recorded, not_examined, batch = 0, 0, []
        for call, repeated in one_call_per_allele(
            read_family_genotypes(bcftools, vcf, samples, str(analysis.reference_build))
        ):
            if analysis_variants and call.variant_id not in analysis_variants:
                continue
            member = members[call.sample]
            if (call.variant_id, member.id) in reviewed:
                continue
            filled = merged and _filled_in(call)
            genotype = "./." if filled else call.genotype
            if merged and not member.is_proband and _informative(replace(call, genotype=genotype)) == 0:
                not_examined += 1
            batch.append(SegregationObservation(
                id=uuid4(), analysis_id=analysis.id, variant_id=call.variant_id, pedigree_member_id=member.id,
                genotype=genotype, zygosity=_zygosity(genotype),
                phase="PHASED" if genotype and "|" in genotype else "UNPHASED",
                phenotype_status=member.affected_status, source=SOURCE,
                metadata_json={"vcf_sample_name": call.sample, "DP": call.depth, "GQ": call.genotype_quality,
                               "AD": call.allele_depths, "artifact_id": str(artifact.id),
                               "artifact_sha256": artifact.sha256,
                               **({"genotype_in_file": call.in_file or call.genotype} if filled or call.in_file else {}),
                               **({"repeated_record_genotypes": repeated} if repeated else {})},
            ))
            if len(batch) >= _BATCH:
                db.add_all(batch); db.flush(); recorded += len(batch); batch = []
        if batch:
            db.add_all(batch); recorded += len(batch)
    finally:
        for path in temporary:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass

    db.flush()
    record_family_evidence(db, analysis)

    from backend.app.infrastructure.audit.service import AuditService

    AuditService(db).record(
        event_type="FAMILY_GENOTYPES_IMPORTED", case_id=analysis.case_id, analysis_id=analysis.id,
        actor_type="HUMAN" if actor_id else "SYSTEM", actor_id=actor_id or "worker", subject_type="ANALYSIS",
        subject_id=str(analysis.id), operation="CREATE",
        after_state={"samples": samples, "missing_samples": missing, "observations": recorded,
                     "members_without_genotypes": missing_members,
                     "merged_file": merged, "not_examined": not_examined,
                     "scope": "ALL_VARIANTS" if selection is None else "CANDIDATE_VARIANTS",
                     "artifact_id": str(artifact.id)},
    )
    db.commit()
    return {"analysis_id": str(analysis.id), "samples": samples, "missing_samples": missing,
            "observations": recorded, "merged_file": merged, "not_examined": not_examined, "source": SOURCE}


ORIGIN_SENTENCES = {
    "DE_NOVO_CANDIDATE": "Not found in either parent.",
    "MATERNAL": "Present in the mother, not in the father.",
    "PATERNAL": "Present in the father, not in the mother.",
    "AMBIGUOUS": "Present in both parents.",
}


def record_family_evidence(db, analysis) -> int:
    """One evidence record per candidate variant with what each relative carries.

    A reviewer who accepts PS2, PM3, PP1 or BS4 has to link the evidence: the relatives' genotypes are that evidence.
    A signed analysis is not touched."""
    from sqlalchemy import select

    from backend.app.application.triage import parental_origin
    from backend.app.domain.candidate_scope import compute_candidate_scope
    from backend.app.domain.evidence import evidence_fingerprint
    from backend.app.infrastructure.db.models import Evidence, PedigreeMember, SegregationObservation

    if analysis.status == "SUCCEEDED":
        return 0
    candidates = compute_candidate_scope(db, analysis).variant_ids
    query = select(SegregationObservation).where(SegregationObservation.analysis_id == analysis.id)
    members = {m.id: m for m in db.scalars(select(PedigreeMember).where(PedigreeMember.case_id == analysis.case_id))}
    ids = sorted(candidates or [], key=str)
    batches = [ids[i:i + _BATCH] for i in range(0, len(ids), _BATCH)] if candidates is not None else [None]
    known = set(db.scalars(select(Evidence.evidence_fingerprint).where(
        Evidence.analysis_id == analysis.id, Evidence.evidence_type == "SEGREGATION")))
    added = 0
    for batch in batches:
        rows: dict[UUID, list] = {}
        for row in db.scalars(query if batch is None else query.where(SegregationObservation.variant_id.in_(batch))):
            rows.setdefault(row.variant_id, []).append(row)
        for variant_id, observations in rows.items():
            relatives, genotypes = [], {}
            for row in sorted(observations, key=lambda r: str(r.pedigree_member_id)):
                member = members.get(row.pedigree_member_id)
                if member is None or member.is_proband:
                    continue
                relation = str(member.relationship_to_proband or "").upper().removeprefix("BIOLOGICAL_")
                genotypes[relation] = row.genotype
                extra = [f"{name} {row.metadata_json[name]}" for name in ("DP", "GQ") if (row.metadata_json or {}).get(name) is not None]
                relatives.append(f"{relation.capitalize() or member.member_identifier} {row.genotype or 'no call'}"
                                 + (f" ({', '.join(extra)})" if extra else ""))
            if not relatives:
                continue
            sentence = ORIGIN_SENTENCES.get(parental_origin(genotypes.get("MOTHER"), genotypes.get("FATHER")), "")
            statement = f"Genotypes of the relatives: {'; '.join(relatives)}. {sentence}".strip()
            payload = {"genotypes": genotypes}
            fingerprint = evidence_fingerprint(
                variant_id=variant_id, analysis_id=analysis.id, evidence_type="SEGREGATION", statement=statement,
                direction="CONTEXTUAL", source_name="Family genotypes", source_version=None, observation_ids=(), payload=payload)
            if fingerprint in known:
                continue
            known.add(fingerprint)
            db.add(Evidence(
                id=uuid4(), variant_id=variant_id, analysis_id=analysis.id, evidence_type="SEGREGATION", statement=statement,
                direction="CONTEXTUAL", source_name="Family genotypes", observation_ids=[],  # reading the file again replaces the rows; the genotypes themselves are in the payload
                payload=payload, created_by_type="SYSTEM", created_by_id="family-genotypes", evidence_fingerprint=fingerprint))
            added += 1
    return added


def record_family_import_failure(db, analysis_id: UUID, error: str, *, actor_id: str | None = None) -> None:
    """The failure is part of the case history, so that the Family page can show it."""
    from backend.app.infrastructure.audit.service import AuditService
    from backend.app.infrastructure.db.models import Analysis

    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        return
    AuditService(db).record(
        event_type="FAMILY_GENOTYPES_IMPORT_FAILED", case_id=analysis.case_id, analysis_id=analysis.id,
        actor_type="HUMAN" if actor_id else "SYSTEM", actor_id=actor_id or "worker", subject_type="ANALYSIS",
        subject_id=str(analysis.id), operation="CREATE", reason=error[:2000],
    )
    db.commit()


def family_import_state(db, analysis_id: UUID) -> dict:
    """The last import of this analysis: NOT_RUN, SUCCEEDED (with counts) or FAILED (with the reason)."""
    from sqlalchemy import select

    from backend.app.infrastructure.db.models import AuditEvent

    event = db.scalar(select(AuditEvent).where(
        AuditEvent.analysis_id == analysis_id,
        AuditEvent.event_type.in_(["FAMILY_GENOTYPES_IMPORTED", "FAMILY_GENOTYPES_IMPORT_FAILED"]),
    ).order_by(AuditEvent.occurred_at.desc()).limit(1))
    if event is None:
        return {"status": "NOT_RUN"}
    if event.event_type == "FAMILY_GENOTYPES_IMPORT_FAILED":
        return {"status": "FAILED", "error": event.reason, "at": event.occurred_at.isoformat()}
    state = event.after_state or {}
    return {"status": "SUCCEEDED", "at": event.occurred_at.isoformat(), "observations": state.get("observations"),
            "samples": state.get("samples") or [], "missing_samples": state.get("missing_samples") or [],
            "merged_file": bool(state.get("merged_file")), "not_examined": state.get("not_examined") or 0,
            "scope": state.get("scope") or "ALL_VARIANTS"}
