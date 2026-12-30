"""What happened to every record of the delivered file, and the signatory's statement about what was not interpreted.

SIRALOOM interprets SNVs and indels of the nuclear chromosomes. A file may also hold structural or copy-number calls,
repeat expansions, mitochondrial calls and records that cannot be read. They are kept, counted and shown. Before a report
is prepared, a person who may sign reports states that they are outside this test or handled elsewhere; the statement is an
audit event, holds only for exactly these counts, and the report names the records.
"""
from __future__ import annotations

from sqlalchemy import select

from backend.app.infrastructure.db.models import AuditEvent, WorkflowStep

EVENT = "UNINTERPRETED_RECORDS_ACKNOWLEDGED"

# (code, routing count, text for the report, whether a signatory must state how it is handled).
# Mitochondrial calls are named in the report without a statement: nearly every genome file has them.
# gVCF reference blocks hold no variant call: they say where the sequence equals the reference.
KINDS = (
    ("STRUCTURAL", "structural_variant_records", "structural variant record(s)", True),
    ("COPY_NUMBER", "cnv_variant_records", "copy-number record(s)", True),
    ("REPEAT_EXPANSION", "repeat_expansion_records", "repeat-expansion record(s)", True),
    ("MITOCHONDRIAL", "mitochondrial_variant_records", "mitochondrial record(s)", False),
    ("GVCF_UNRESOLVED", "gvcf_unresolved_variant_records", "gVCF record(s) with an unresolved alternate allele", True),
    ("SPANNING_UNRESOLVED", "unresolved_spanning_deletion_records",
     "record(s) of a deletion described elsewhere whose deletion was not found in the file", True),
    ("SYMBOLIC_BESIDE", "symbolic_alleles_beside_variants",
     "symbolic allele(s) written in the same record as an interpreted variant", True),
    ("TELOMERE", "telomere_records", "telomere coordinate record(s)", True),
    ("TELOMERE_AFTER", "telomere_after_contig_records", "record(s) after the end of a chromosome", True),
    ("NON_PRIMARY", "non_primary_contig_records", "record(s) outside the primary assembly", False),
    ("REFERENCE_ONLY", "reference_only_records", "record(s) without an alternate allele", False),
    ("GVCF_REFERENCE_BLOCKS", "gvcf_reference_blocks", "gVCF reference block(s)", False),
)


def record_disposition(db, analysis_id) -> dict:
    steps = {s.step_id: s.metadata_json or {} for s in db.scalars(select(WorkflowStep).where(
        WorkflowStep.analysis_id == analysis_id, WorkflowStep.step_id.in_(("validate_input", "normalize", "annotate"))))}
    normalize = steps.get("normalize") or {}
    routing = normalize.get("routing") or {}
    groups = [{"code": code, "count": int(routing.get(key) or 0), "text": text, "statement_required": required,
               "named_in_report": required or code == "MITOCHONDRIAL"}
              for code, key, text, required in KINDS]
    # DeepVariant writes the places it looked at and called 0/0; a family file has the variants of the relatives alone.
    groups.append({"code": "PATIENT_WITHOUT_VARIANT", "count": int(normalize.get("excluded_reference_only_genotype_allele_count") or 0),
                   "text": "change(s) in the file that the patient does not have", "statement_required": False})
    unreadable = [entry for step, key in (("validate_input", "record_sieve"), ("normalize", "record_sieve_reference"))
                  for entry in [(steps.get(step) or {}).get(key) or {}]]
    groups.append({"code": "UNREADABLE", "count": sum(int(u.get("set_aside_count") or 0) for u in unreadable),
                   "text": "unreadable record(s)", "statement_required": False,
                   "examples": [row for u in unreadable for row in (u.get("set_aside") or [])][:50]})
    annotate = steps.get("annotate") or {}
    groups.append({"code": "NOT_ANNOTATED", "count": int(annotate.get("quarantined_record_count") or 0),
                   "text": "record(s) the annotation tool declined", "statement_required": False,
                   "examples": (annotate.get("quarantined_records") or [])[:50]})
    groups = [g for g in groups if g["count"]]
    needed = {g["code"]: g["count"] for g in groups if g["statement_required"]}
    statement = None
    if needed:
        event = db.scalar(select(AuditEvent).where(AuditEvent.analysis_id == analysis_id, AuditEvent.event_type == EVENT)
                          .order_by(AuditEvent.occurred_at.desc()).limit(1))
        if event is not None and (event.after_state or {}).get("counts") == needed:
            statement = {"reason": event.reason, "actor_id": event.actor_id, "at": event.occurred_at.isoformat()}
    return {
        "source_records": routing.get("source_record_count"),
        "interpreted_source_records": routing.get("sequence_records"),
        "variants": normalize.get("record_count"),
        "groups": groups,
        "statement_counts": needed,
        "statement": statement,
        "statement_missing": bool(needed) and statement is None,
    }
