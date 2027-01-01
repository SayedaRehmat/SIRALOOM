from __future__ import annotations

import base64
import gzip
import hashlib
import json
import os
import re
import shutil
import struct
import zlib
import subprocess
import tempfile
from uuid import uuid4
from contextlib import ExitStack
from functools import lru_cache
from pathlib import Path

from backend.app.domain.vcf_validation import (
    StrictVCFValidationError,
    _base_modification_field_kind,
    _parse_field_definition,
    _reserved_base_modification_format_definition,
    _reserved_vcf45_info_definition,
    compute_vcf45_record_span,
    declared_vcf_contig_lengths,
)

GVCF_WILDCARD_ALLELES = {"<NON_REF>", "<*>"}
# "*" says that this copy is removed by a deletion written in an earlier record. That deletion is interpreted
# from its own record; "*" itself is not a variant.
SPANNING_DELETION_ALLELE = "*"
_SEQUENCE_ALLELE = re.compile(r"[ACGTN]+", re.IGNORECASE)


def is_sequence_allele(alternate: str) -> bool:
    """A written-out DNA change (SNV, insertion, deletion, MNV), the only kind of allele SIRALOOM interprets.

    Rule for every record: a sequence allele of the patient is never set aside because of another allele in the
    same record ("*", <DEL>, a breakend, <NON_REF>). The other allele is dropped after splitting, not the record.
    """
    return _SEQUENCE_ALLELE.fullmatch(alternate) is not None


def holds_called_sequence_allele(fields: list[str]) -> bool:
    """Whether a sample of this record carries a written-out DNA change (no genotype given: assume so)."""
    alts = fields[4].split(",")
    sequence = {str(index) for index, alt in enumerate(alts, start=1) if is_sequence_allele(alt)}
    if not sequence:
        return False
    if len(fields) < 10 or fields[8].split(":")[0] != "GT":
        return True
    return any(sequence.intersection(re.split(r"[/|]", sample.split(":", 1)[0])) for sample in fields[9:])


SOURCE_RECORD_TAG = "SIRALOOM_SOURCE"
SOURCE_RECORD_TAG_HEADER = (
    '##INFO=<ID=SIRALOOM_SOURCE,Number=1,Type=String,'
    'Description="Base64url JSON source record identity and ALT mapping">')


def _is_mitochondrial_contig(chrom: str) -> bool:
    normalized = chrom.strip().lower()
    if normalized.startswith("chr"):
        normalized = normalized[3:]
    return normalized in {"m", "mt", "mitochondrial", "mitochondrion_genome"} or chrom.upper() in {
        "NC_012920",
        "NC_012920.1",
    }


def _routing_info_values(info_text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    if info_text in {"", "."}:
        return values
    for item in info_text.split(";"):
        key, separator, value = item.partition("=")
        if key:
            values[key.upper()] = value if separator else ""
    return values


def _symbolic_alt_body(alt: str) -> str:
    if len(alt) > 2 and alt.startswith("<") and alt.endswith(">"):
        return alt[1:-1].upper()
    return ""


def _is_repeat_expansion_record(
    alts: list[str],
    info_values: dict[str, str],
    format_keys: list[str],
) -> bool:
    svtype = info_values.get("SVTYPE", "").upper()
    if svtype in {"STR", "CNV:TR"} or svtype.startswith("STR:"):
        return True

    symbolic_bodies = [_symbolic_alt_body(alt) for alt in alts]
    if any(
        body.startswith(("STR", "VNTR", "REPEAT", "CNV:TR"))
        for body in symbolic_bodies
    ):
        return True

    info_keys = set(info_values)
    format_key_set = {key.upper() for key in format_keys}
    if {"TRID", "MOTIFS"}.issubset(info_keys):
        return True
    if {"RU", "REPID"}.issubset(info_keys):
        return True
    if "RU" in info_keys and {"REPCN", "REPCI"}.intersection(format_key_set):
        return True
    return False


def _is_copy_number_record(
    alts: list[str],
    info_values: dict[str, str],
    format_keys: list[str],
) -> bool:
    if info_values.get("SVTYPE", "").upper() == "CNV":
        return True

    symbolic_bodies = [_symbolic_alt_body(alt) for alt in alts]
    if any(
        body == "CNV" or (body.startswith("CNV:") and not body.startswith("CNV:TR"))
        for body in symbolic_bodies
    ):
        return True

    copy_number_fields = {"CN", "CNL", "CNQ"}
    info_keys = set(info_values)
    format_key_set = {key.upper() for key in format_keys}
    has_copy_number_evidence = bool(copy_number_fields.intersection(info_keys | format_key_set))
    has_del_dup_allele = any(body in {"DEL", "DUP"} for body in symbolic_bodies)
    return has_copy_number_evidence and has_del_dup_allele


# Only the primary assembly is interpreted: autosomes 1-22, X, Y and the mitochondrion, under the UCSC/Ensembl,
# RefSeq (NC_0000xx / NC_012920) or GenBank (CM0006xx / J01415) names. Everything else a caller can emit
# (HLA alleles, decoys, unplaced/unlocalised scaffolds, alternate loci, patches, EBV, names never seen before) is
# listed and excluded from interpretation, never silently dropped. This is an allow-list on purpose: an unknown
# contig name cannot reach the annotation tools. A run where most records fall outside it (unexpected naming or
# the wrong species/build) is stopped by the caller, not quietly emptied.
PRIMARY_CONTIG = re.compile(
    r"^(?:(?:chr)?(?:[1-9]|1[0-9]|2[0-2]|X|Y|M|MT)"
    r"|NC_0000(?:0[1-9]|1[0-9]|2[0-4])\.\d+|NC_012920\.\d+"
    r"|CM0006(?:6[3-9]|7[0-9]|8[0-6])\.\d+|J01415\.\d+)$",
    re.IGNORECASE,
)


def is_primary_contig(name: str) -> bool:
    return bool(PRIMARY_CONTIG.match(str(name)))


def is_non_primary_contig(name: str) -> bool:
    return not is_primary_contig(name)


def _in_reference(chrom: str, lengths: dict[str, int]) -> bool:
    return chrom in lengths or ("chr" + chrom) in lengths or (chrom.startswith("chr") and chrom[3:] in lengths)


def route_vcf_records(
    input_path: str | Path,
    output_dir: str | Path,
    *,
    reference_contig_lengths: dict[str, int] | None = None,
    unresolved_spanning_deletion_record_indexes: set[int] | None = None,
) -> dict:
    """Partition a validated VCF without changing records or sample semantics.

    Only sequence-resolved records are sent to ordinary normalization. GVCF
    reference blocks and structural records are copied byte-for-text unchanged
    into separate review artifacts. A GVCF variant is eligible for the
    sequence path when every called genotype avoids wildcard alleles and any
    missing VCFv4.5 genotype is explained by an active sample-specific reference
    block. Such missing genotypes remain missing; they are never converted to
    reference calls. BCFtools 1.25 ``view -A`` removes only unseen wildcards.
    """
    import gzip

    source = Path(input_path)
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    coordinate_lengths = (
        reference_contig_lengths
        if reference_contig_lengths is not None
        else declared_vcf_contig_lengths(source)
    )
    names = {
        # Compressed: a genome's sequence records with their provenance tags are several gigabytes as text.
        "sequence": output / "sequence-input.vcf.gz",
        "gvcf_blocks": output / "gvcf-reference-blocks.vcf",
        "gvcf_unresolved": output / "gvcf-unresolved-variants.vcf",
        "structural": output / "structural-variants.vcf",
        "cnv": output / "copy-number-variants.vcf",
        "repeat_expansions": output / "repeat-expansion-variants.vcf",
        "mitochondrial": output / "mitochondrial-variants.vcf",
        "spanning_deletions": output / "spanning-deletion-records.vcf",
        "telomere": output / "telomere-records.vcf",
        "telomere_after": output / "telomere-after-contig-records.vcf",
        "non_primary": output / "non-primary-contig-records.vcf",
        "exclusions": output / "excluded-source-records.jsonl",
    }
    opener = gzip.open if source.name.lower().endswith((".gz", ".bgz")) else open
    headers: list[str] = []
    counts = {key: 0 for key in names}
    counts["reference_only"] = 0
    counts["unresolved_spanning_deletions"] = 0
    counts["star_alleles_beside_variants"] = 0
    counts["symbolic_alleles_beside_variants"] = 0
    unresolved_star_indexes = unresolved_spanning_deletion_record_indexes or set()
    counts["reference_only_genotype_alleles"] = 0
    handles = {}
    sample_count = 0
    source_record_index = 0
    fileformat: str | None = None
    active_vcf45_reference_blocks: dict[int, tuple[str, int]] = {}
    active_vcf45_block_chrom: str | None = None
    exclusion_handle = None
    excluded_source_record_indexes: set[int] = set()
    set_aside_called_variants: dict[str, int] = {}

    def record_exclusion(
        record: str,
        reason_code: str,
        routed_type: str,
        *,
        source_alt_index: int | None = None,
    ) -> None:
        nonlocal exclusion_handle
        if exclusion_handle is None:
            exclusion_handle = stack.enter_context(
                names["exclusions"].open("w", encoding="utf-8", newline="\n")
            )
        fields = record.split("\t")
        entry = {
            "schema_version": "1",
            "source_record_index": source_record_index,
            "source_record_sha256": hashlib.sha256(record.encode("utf-8")).hexdigest(),
            "chrom": fields[0],
            "pos": fields[1],
            "id": fields[2],
            "ref": fields[3],
            "alt": fields[4],
            "reason_code": reason_code,
            "routed_artifact_type": routed_type,
        }
        if source_alt_index is not None:
            entry["source_alt_index"] = source_alt_index
        else:
            excluded_source_record_indexes.add(source_record_index)
            if holds_called_sequence_allele(fields):
                set_aside_called_variants[reason_code] = set_aside_called_variants.get(reason_code, 0) + 1
        exclusion_handle.write(json.dumps(entry, sort_keys=True, separators=(",", ":")) + "\n")

    def record_reference_genotype_exclusions(record: str, fields: list[str], alts: list[str]) -> None:
        if sample_count == 0 or len(fields) < 10:
            return
        format_keys = fields[8].split(":")
        if "GT" not in format_keys:
            return
        gt_index = format_keys.index("GT")
        called_alt_indexes: set[int] = set()
        for sample in fields[9:]:
            values = sample.split(":")
            if gt_index >= len(values):
                return
            genotype = values[gt_index]
            alleles = re.split(r"[/|]", genotype)
            if not alleles or any(not allele.isdigit() for allele in alleles):
                return
            called_alt_indexes.update(int(allele) for allele in alleles if int(allele) > 0)
        for index, alternate in enumerate(alts, start=1):
            if is_sequence_allele(alternate) and index not in called_alt_indexes:
                counts["reference_only_genotype_alleles"] += 1
                record_exclusion(
                    record,
                    "REFERENCE_ONLY_GENOTYPE",
                    "SEQUENCE_NORMALIZATION_CANDIDATE_FILTER",
                    source_alt_index=index,
                )
    with ExitStack() as stack:
        def emit(key: str, record: str) -> None:
            handle = handles.get(key)
            if handle is None:
                if key == "sequence":
                    handle = stack.enter_context(
                        gzip.open(names[key], "wt", encoding="utf-8", newline="\n", compresslevel=1)
                    )
                else:
                    handle = stack.enter_context(names[key].open("w", encoding="utf-8", newline="\n"))
                handles[key] = handle
                for header in headers:
                    if key == "sequence" and header.startswith("#CHROM\t"):
                        handle.write(SOURCE_RECORD_TAG_HEADER + "\n")
                    handle.write(header + "\n")
            if key == "sequence":
                record_fields = record.split("\t")
                if any(
                    item.startswith(SOURCE_RECORD_TAG + "=")
                    for item in record_fields[7].split(";")
                ):
                    raise VCFToolError(
                        f"Input VCF record already contains reserved INFO tag {SOURCE_RECORD_TAG}."
                    )
                source_alts = record_fields[4].split(",")
                source_payload = {
                    "schema_version": "1",
                    "source_record_index": source_record_index,
                    "source_record_sha256": hashlib.sha256(record.encode("utf-8")).hexdigest(),
                    "source_alt_count": len(source_alts),
                    "normalized_alt_source_indexes": [
                        index
                        for index, alternate in enumerate(source_alts, start=1)
                        if alternate not in GVCF_WILDCARD_ALLELES
                    ],
                }
                encoded_payload = base64.urlsafe_b64encode(
                    json.dumps(source_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
                ).decode("ascii").rstrip("=")
                source_info = f"{SOURCE_RECORD_TAG}={encoded_payload}"
                record_fields[7] = (
                    f"{record_fields[7]};{source_info}"
                    if record_fields[7] not in {"", "."}
                    else source_info
                )
                record = "\t".join(record_fields)
            handle.write(record + "\n")
            counts[key] += 1

        with opener(source, "rt", encoding="utf-8-sig") as handle:
            for raw in handle:
                line = raw.rstrip("\r\n")
                if line.startswith("#"):
                    if line.startswith("##fileformat="):
                        fileformat = line.split("=", 1)[1].strip()
                    if line.startswith(f"##INFO=<ID={SOURCE_RECORD_TAG},"):
                        raise VCFToolError(
                            f"Input VCF already declares reserved INFO tag {SOURCE_RECORD_TAG}."
                        )
                    headers.append(line)
                    if line.startswith("#CHROM\t"):
                        sample_count = max(0, len(line.split("\t")) - 9)
                    continue
                fields = line.split("\t")
                if len(fields) < 8:
                    raise VCFToolError("Cannot route malformed VCF record with fewer than 8 columns.")
                source_record_index += 1
                alts = fields[4].split(",")
                if alts == ["."]:
                    counts["reference_only"] += 1
                    record_exclusion(line, "NO_ALTERNATE_ALLELE", "REFERENCE_ONLY_RECORDS")
                    continue
                try:
                    position = int(fields[1])
                except ValueError as exc:
                    raise VCFToolError("Cannot route VCF record with a non-integer POS.") from exc
                # Track VCFv4.5 reference blocks independently for each sample.
                # Strict validation has already checked LEN/END and overlap
                # semantics; this state distinguishes a spec-valid missing GT
                # inside a preceding block from an unexplained missing call.
                chrom = fields[0]
                if active_vcf45_block_chrom != chrom:
                    active_vcf45_reference_blocks.clear()
                    active_vcf45_block_chrom = chrom
                else:
                    for sample_index, (block_chrom, block_end) in list(active_vcf45_reference_blocks.items()):
                        if block_chrom != chrom or position > block_end:
                            del active_vcf45_reference_blocks[sample_index]
                covered_vcf45_block_samples = {
                    sample_index
                    for sample_index, (block_chrom, block_end) in active_vcf45_reference_blocks.items()
                    if block_chrom == chrom and position <= block_end
                }
                if (
                    fileformat == "VCFv4.5"
                    and position > 0
                    and position != coordinate_lengths.get(chrom, -2) + 1
                ):
                    record_span = compute_vcf45_record_span(fields, source_record_index)
                    if record_span is not None:
                        for sample_index, block_length in record_span[1]:
                            active_vcf45_reference_blocks[sample_index] = (
                                chrom,
                                position + block_length - 1,
                            )
                if is_non_primary_contig(chrom):
                    # Outside the interpreted primary assembly (see PRIMARY_CONTIG): VEP has no annotation for such
                    # contigs and skips them (a lab GATK genome on the full analysis set failed annotation with
                    # 1,066 skipped records). Listed and excluded.
                    emit("non_primary", line)
                    in_reference = reference_contig_lengths is not None and _in_reference(chrom, reference_contig_lengths)
                    record_exclusion(
                        line,
                        "NON_PRIMARY_ASSEMBLY_CONTIG" if in_reference or reference_contig_lengths is None
                        else "CONTIG_NOT_IN_SELECTED_REFERENCE",
                        "NON_PRIMARY_CONTIG_RECORDS",
                    )
                    continue
                if position == 0:
                    emit("telomere", line)
                    record_exclusion(line, "VCF_TELOMERE_COORDINATE_UNSUPPORTED", "TELOMERE_COORDINATE_RECORDS")
                    continue
                if position == coordinate_lengths.get(fields[0], -2) + 1:
                    emit("telomere_after", line)
                    record_exclusion(line, "VCF_TELOMERE_COORDINATE_UNSUPPORTED", "TELOMERE_AFTER_CONTIG_RECORDS")
                    continue
                wildcard_indexes = {i + 1 for i, alt in enumerate(alts) if alt in GVCF_WILDCARD_ALLELES}
                if wildcard_indexes and all(alt in GVCF_WILDCARD_ALLELES for alt in alts):
                    emit("gvcf_blocks", line)
                    record_exclusion(line, "GVCF_REFERENCE_CONFIDENCE_ANALYSIS_UNSUPPORTED", "GVCF_REFERENCE_BLOCKS")
                    continue

                info_values = _routing_info_values(fields[7])
                format_keys = fields[8].split(":") if len(fields) > 8 else []
                if _is_mitochondrial_contig(fields[0]):
                    emit("mitochondrial", line)
                    record_exclusion(
                        line,
                        "MITOCHONDRIAL_VARIANT_PIPELINE_PENDING",
                        "MITOCHONDRIAL_VARIANT_RECORDS",
                    )
                    continue
                has_sequence_allele = any(is_sequence_allele(alt) for alt in alts)
                symbolic_indexes = [
                    index for index, alt in enumerate(alts, start=1)
                    if alt not in GVCF_WILDCARD_ALLELES and alt != SPANNING_DELETION_ALLELE and not is_sequence_allele(alt)
                ]
                beside_variant = has_sequence_allele and bool(symbolic_indexes)
                if not beside_variant and _is_repeat_expansion_record(alts, info_values, format_keys):
                    emit("repeat_expansions", line)
                    record_exclusion(
                        line,
                        "REPEAT_EXPANSION_PIPELINE_PENDING",
                        "REPEAT_EXPANSION_RECORDS",
                    )
                    continue
                if not beside_variant and _is_copy_number_record(alts, info_values, format_keys):
                    emit("cnv", line)
                    record_exclusion(
                        line,
                        "CNV_PIPELINE_PENDING",
                        "CNV_VARIANT_RECORDS",
                    )
                    continue
                # A record such as ALT "*,G" also holds a real variant of the patient (one copy deleted, the other
                # changed): it continues below and only its "*" allele is dropped after splitting. Records with
                # nothing but "*" have no variant of their own.
                star_beside_variant = SPANNING_DELETION_ALLELE in alts and has_sequence_allele
                if SPANNING_DELETION_ALLELE in alts and not has_sequence_allele and not symbolic_indexes:
                    emit("spanning_deletions", line)
                    unresolved_context = source_record_index in unresolved_star_indexes
                    if unresolved_context:
                        counts["unresolved_spanning_deletions"] += 1
                    record_exclusion(
                        line,
                        (
                            "UNRESOLVED_SPANNING_DELETION_CONTEXT"
                            if unresolved_context
                            else "SPANNING_DELETION_NOT_INTERPRETED"
                        ),
                        "SPANNING_DELETION_RECORDS",
                    )
                    continue
                is_structural = bool(symbolic_indexes) and not beside_variant
                if is_structural:
                    emit("structural", line)
                    record_exclusion(line, "STRUCTURAL_VARIANT_INTERPRETATION_UNSUPPORTED", "STRUCTURAL_VARIANT_RECORDS")
                    continue
                if wildcard_indexes:
                    concrete_alts = [alt for alt in alts if alt not in GVCF_WILDCARD_ALLELES]
                    if not concrete_alts:
                        emit("gvcf_blocks", line)
                        record_exclusion(line, "GVCF_REFERENCE_CONFIDENCE_ANALYSIS_UNSUPPORTED", "GVCF_REFERENCE_BLOCKS")
                        continue
                    # A variant is resolved when a sample's genotype names it, whatever the wildcard or the other
                    # samples say, or when no genotype points at the wildcard.
                    gt_index = format_keys.index("GT") if "GT" in format_keys else None
                    called_sequence = False
                    fully_unseen = sample_count > 0 and gt_index is not None
                    if fully_unseen:
                        for sample_index, sample in enumerate(fields[9:], start=1):
                            sample_values = sample.split(":")
                            gt = sample_values[gt_index] if gt_index < len(sample_values) else ""
                            if gt == "." and fileformat == "VCFv4.5" and sample_index in covered_vcf45_block_samples:
                                # The validator proved this sample is inside a preceding reference block.
                                # Preserve its missing GT; do not convert it to 0/0.
                                continue
                            for allele in re.split(r"[/|]", gt):
                                if not allele.isdigit() or int(allele) in wildcard_indexes:
                                    fully_unseen = False
                                elif 0 < int(allele) <= len(alts) and is_sequence_allele(alts[int(allele) - 1]):
                                    called_sequence = True
                    if not (fully_unseen or called_sequence):
                        emit("gvcf_unresolved", line)
                        record_exclusion(line, "GVCF_VARIANT_ALLELE_UNRESOLVED", "UNRESOLVED_GVCF_VARIANTS")
                        continue
                emit("sequence", line)
                counts["star_alleles_beside_variants"] += int(star_beside_variant)
                for index in symbolic_indexes:
                    counts["symbolic_alleles_beside_variants"] += 1
                    record_exclusion(
                        line, "SYMBOLIC_ALLELE_BESIDE_VARIANT_NOT_INTERPRETED", "SYMBOLIC_ALLELE_OF_INTERPRETED_RECORD",
                        source_alt_index=index,
                    )
                record_reference_genotype_exclusions(line, fields, alts)
    record_disposition_counts = {
        "sequence": counts["sequence"],
        "gvcf_reference_blocks": counts["gvcf_blocks"],
        "gvcf_unresolved_variants": counts["gvcf_unresolved"],
        "structural_variants": counts["structural"],
        "copy_number_variants": counts["cnv"],
        "repeat_expansions": counts["repeat_expansions"],
        "mitochondrial_variants": counts["mitochondrial"],
        "spanning_deletions": counts["spanning_deletions"],
        "telomere_coordinates": counts["telomere"],
        "after_contig_coordinates": counts["telomere_after"],
        "non_primary_contigs": counts["non_primary"],
        "reference_only": counts["reference_only"],
    }
    routed_record_count = sum(record_disposition_counts.values())
    if routed_record_count != source_record_index:
        raise VCFToolError(
            "VCF routing record reconciliation failed: "
            f"source_records={source_record_index}, routed_records={routed_record_count}, "
            f"dispositions={record_disposition_counts!r}"
        )

    return {
        "routing_version": "4",
        "source_record_count": source_record_index,
        "records_total": routed_record_count,
        "record_reconciliation": {
            "method": "SOURCE_RECORD_INDEX_VS_EXCLUSIVE_ROUTING_DISPOSITIONS",
            "source_records": source_record_index,
            "routed_records": routed_record_count,
            "delta": source_record_index - routed_record_count,
            "balanced": source_record_index == routed_record_count,
            "disposition_counts": record_disposition_counts,
        },
        "excluded_source_record_count": len(excluded_source_record_indexes),
        # Balanced record counts do not prove that nothing important was set aside; this says what was.
        "set_aside_called_variants": set_aside_called_variants,
        "called_variants_of_other_pipelines": sum(
            set_aside_called_variants.get(code, 0) for code in ("REPEAT_EXPANSION_PIPELINE_PENDING", "CNV_PIPELINE_PENDING")
        ),
        "sequence_records": counts["sequence"],
        "reference_only_records": counts["reference_only"],
        "gvcf_reference_blocks": counts["gvcf_blocks"],
        "gvcf_unresolved_variant_records": counts["gvcf_unresolved"],
        "structural_variant_records": counts["structural"],
        "cnv_variant_records": counts["cnv"],
        "repeat_expansion_records": counts["repeat_expansions"],
        "mitochondrial_variant_records": counts["mitochondrial"],
        "spanning_deletion_records": counts["spanning_deletions"],
        "unresolved_spanning_deletion_records": counts["unresolved_spanning_deletions"],
        "star_alleles_beside_variants": counts["star_alleles_beside_variants"],
        "symbolic_alleles_beside_variants": counts["symbolic_alleles_beside_variants"],
        "telomere_records": counts["telomere"],
        "telomere_after_contig_records": counts["telomere_after"],
        "non_primary_contig_records": counts["non_primary"],
        "reference_only_genotype_alleles": counts["reference_only_genotype_alleles"],
        "exclusion_manifest_path": str(names["exclusions"]) if exclusion_handle is not None else None,
        "exclusion_manifest_records": sum(counts[key] for key in (
            "reference_only", "gvcf_blocks", "gvcf_unresolved", "structural",
            "spanning_deletions", "telomere", "telomere_after", "non_primary",
            "reference_only_genotype_alleles", "symbolic_alleles_beside_variants", "cnv", "repeat_expansions", "mitochondrial",
        )),
        "sequence_path": str(names["sequence"]) if counts["sequence"] else None,
        "gvcf_blocks_path": str(names["gvcf_blocks"]) if counts["gvcf_blocks"] else None,
        "gvcf_unresolved_path": str(names["gvcf_unresolved"]) if counts["gvcf_unresolved"] else None,
        "structural_path": str(names["structural"]) if counts["structural"] else None,
        "cnv_path": str(names["cnv"]) if counts["cnv"] else None,
        "repeat_expansion_path": str(names["repeat_expansions"]) if counts["repeat_expansions"] else None,
        "mitochondrial_path": str(names["mitochondrial"]) if counts["mitochondrial"] else None,
        "spanning_deletions_path": str(names["spanning_deletions"]) if counts["spanning_deletions"] else None,
        "telomere_path": str(names["telomere"]) if counts["telomere"] else None,
        "telomere_after_contig_path": str(names["telomere_after"]) if counts["telomere_after"] else None,
        "non_primary_contig_path": str(names["non_primary"]) if counts["non_primary"] else None,
        "gvcf_wildcard_policy": "BCFTOOLS_VIEW_TRIM_UNSEEN_AT_VARIANT_SITES",
    }


MNV_POLICY = "PRESERVE"
MULTIALLELIC_POLICY = "SPLIT_WITH_BCFTOOLS"
MULTIALLELIC_OVERLAP_POLICY = "MISSING_OTHER_ALT"
ORIGINAL_RECORD_TAG = "SIRALOOM_ORIG"
SOURCE_GT_FORMAT_TAG = "SIRALOOM_SOURCE_GT"
SOURCE_ALT_COUNT_FORMAT_TAG = "SIRALOOM_SOURCE_ALT_COUNT"


class VCFToolError(RuntimeError):
    pass


class VCFToolUnavailable(VCFToolError):
    """A required VCF tool could not execute; retry after operational recovery."""


_BGZF_EOF_MARKER = bytes.fromhex(
    "1f8b08040000000000ff0600424302001b0003000000000000000000"
)


def _validate_regular_gzip_stream(path: Path) -> dict:
    """Fully consume a gzip stream without misclassifying it as BGZF."""
    try:
        with gzip.open(path, "rb") as handle:
            while handle.read(1024 * 1024):
                pass
    except (OSError, EOFError, zlib.error) as exc:
        raise VCFToolError(
            f"Compressed VCF is corrupt or truncated: {path.name}: {exc}"
        ) from exc
    return {
        "format": "GZIP",
        "valid": True,
        "bgzf": False,
        "eof_marker_present": None,
        "block_count": None,
        "uncompressed_bytes": None,
        "random_access_capable": False,
    }


def inspect_vcf_compression(path: str | Path) -> dict:
    """Classify and integrity-check gzip/BGZF VCF streams.

    Ordinary gzip is fully decompressed and reported as sequential-only.
    BGZF is parsed block-by-block, including each BC/BSIZE boundary, gzip
    checksum/trailer, and the canonical terminal BGZF EOF marker.
    """
    vcf_path = Path(path)
    if not vcf_path.is_file():
        raise VCFToolError(f"Compressed VCF does not exist: {vcf_path.name}")

    try:
        with vcf_path.open("rb") as handle:
            first_header = handle.read(12)
            if len(first_header) < 10 or first_header[:3] != b"\x1f\x8b\x08":
                raise VCFToolError(
                    f"Compressed VCF has an invalid gzip header: {vcf_path.name}"
                )
            if not (first_header[3] & 0x04):
                return _validate_regular_gzip_stream(vcf_path)
            if len(first_header) < 12:
                raise VCFToolError(
                    f"Compressed VCF has a truncated gzip extra-field header: {vcf_path.name}"
                )
            xlen = int.from_bytes(first_header[10:12], "little")
            extra = handle.read(xlen)
            if len(extra) != xlen:
                raise VCFToolError(
                    f"Compressed VCF has a truncated gzip extra field: {vcf_path.name}"
                )
            bc_found = False
            cursor = 0
            while cursor + 4 <= len(extra):
                subfield_id = extra[cursor:cursor + 2]
                subfield_length = int.from_bytes(extra[cursor + 2:cursor + 4], "little")
                cursor += 4
                if cursor + subfield_length > len(extra):
                    raise VCFToolError(
                        f"BGZF extra-field boundary is invalid: {vcf_path.name}"
                    )
                if subfield_id == b"BC":
                    if bc_found or subfield_length != 2:
                        raise VCFToolError(
                            f"BGZF BC subfield is invalid: {vcf_path.name}"
                        )
                    bc_found = True
                cursor += subfield_length
            if cursor != len(extra):
                raise VCFToolError(
                    f"Compressed VCF gzip extra-field boundary is invalid: {vcf_path.name}"
                )
            if not bc_found:
                return _validate_regular_gzip_stream(vcf_path)
            handle.seek(0)
            block_count = 0
            uncompressed_bytes = 0
            eof_marker_present = False
            while True:
                block_start = handle.tell()
                fixed = handle.read(12)
                if not fixed:
                    break
                if len(fixed) != 12 or fixed[:3] != b"\x1f\x8b\x08" or not (fixed[3] & 0x04):
                    raise VCFToolError(
                        f"BGZF block header is malformed at byte offset {block_start}."
                    )
                if fixed[3] != 0x04:
                    raise VCFToolError(
                        f"BGZF block must use only the FEXTRA gzip flag at byte offset {block_start}."
                    )
                block_xlen = int.from_bytes(fixed[10:12], "little")
                block_extra = handle.read(block_xlen)
                if len(block_extra) != block_xlen:
                    raise VCFToolError(
                        f"BGZF extra field is truncated at byte offset {block_start}."
                    )
                block_size_value = None
                cursor = 0
                while cursor + 4 <= len(block_extra):
                    subfield_id = block_extra[cursor:cursor + 2]
                    subfield_length = int.from_bytes(
                        block_extra[cursor + 2:cursor + 4], "little"
                    )
                    cursor += 4
                    if cursor + subfield_length > len(block_extra):
                        raise VCFToolError(
                            f"BGZF extra-field boundary is invalid at byte offset {block_start}."
                        )
                    if subfield_id == b"BC":
                        if block_size_value is not None or subfield_length != 2:
                            raise VCFToolError(
                                f"BGZF BC subfield is invalid at byte offset {block_start}."
                            )
                        block_size_value = int.from_bytes(
                            block_extra[cursor:cursor + 2], "little"
                        ) + 1
                    cursor += subfield_length
                if cursor != len(block_extra):
                    raise VCFToolError(
                        f"BGZF extra-field boundary is invalid at byte offset {block_start}."
                    )
                header_size = 12 + block_xlen
                if block_size_value is None or block_size_value < header_size + 8:
                    raise VCFToolError(
                        f"BGZF block size is invalid at byte offset {block_start}."
                    )
                remaining_size = block_size_value - header_size
                remainder = handle.read(remaining_size)
                if len(remainder) != remaining_size:
                    raise VCFToolError(
                        f"BGZF block is truncated at byte offset {block_start}."
                    )
                block = fixed + block_extra + remainder
                try:
                    decoder = zlib.decompressobj(wbits=31)
                    uncompressed = decoder.decompress(block) + decoder.flush()
                except zlib.error as exc:
                    raise VCFToolError(
                        f"BGZF block decompression or CRC validation failed at byte offset {block_start}."
                    ) from exc
                if not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
                    raise VCFToolError(
                        f"BGZF block boundary or gzip trailer is invalid at byte offset {block_start}."
                    )
                if len(uncompressed) > 65536:
                    raise VCFToolError(
                        f"BGZF block expands beyond 65536 bytes at byte offset {block_start}."
                    )
                if block == _BGZF_EOF_MARKER:
                    if handle.read(1):
                        raise VCFToolError(
                            "BGZF EOF marker is not the final block in the compressed VCF."
                        )
                    eof_marker_present = True
                    break
                block_count += 1
                uncompressed_bytes += len(uncompressed)
    except VCFToolError:
        raise
    except (OSError, EOFError, zlib.error) as exc:
        raise VCFToolError(
            f"Cannot inspect compressed VCF integrity: {vcf_path.name}: {exc}"
        ) from exc

    if block_count == 0 and not eof_marker_present:
        raise VCFToolError(f"Compressed VCF contains no BGZF data blocks: {vcf_path.name}")
    if not eof_marker_present:
        raise VCFToolError(
            f"BGZF EOF marker is missing; the compressed VCF may be truncated: {vcf_path.name}"
        )
    return {
        "format": "BGZF",
        "valid": True,
        "bgzf": True,
        "eof_marker_present": True,
        "block_count": block_count,
        "uncompressed_bytes": uncompressed_bytes,
        "random_access_capable": True,
    }



def bcftools_available(executable: str = "bcftools") -> bool:
    return Path(executable).is_file() or shutil.which(executable) is not None


def _run_bcftools_command(
    command: list[str],
    *,
    persistent_execution,
    workflow_id: str,
    operation: str,
    workspace: Path,
    input_paths: list[Path],
    output_paths: list[Path],
    timeout_seconds: int,
    execution_id_override: str | None = None,
):
    """Run one BCFtools command through the durable common executor when configured."""
    if persistent_execution is None:
        return subprocess.run(command, capture_output=True, text=True, timeout=timeout_seconds, check=False)

    from backend.app.config import settings
    from backend.app.domain.tool_execution import (
        InputArtifact, OutputArtifact, ToolExecutionRequest, ToolIdentity,
        current_platform_id, sha256_file,
    )
    from backend.app.infrastructure.db.models import ExecutionEnvironmentRegistration

    executable = Path(shutil.which(command[0]) or command[0]).resolve(strict=True)
    environment = persistent_execution.db.get(
        ExecutionEnvironmentRegistration, persistent_execution.environment_registration_id
    )
    if environment is None:
        raise VCFToolError("Persistent BCFtools execution environment registration is missing.")
    profile = ToolIdentity(
        tool_id="bcftools",
        version=settings.bcftools_version,
        profile_id=settings.bcftools_profile_id,
        executable=str(executable),
        executable_sha256=sha256_file(executable),
        platform=current_platform_id(),
        qualification_status="SOFTWARE_QUALIFIED",
        version_args=("--version",),
        version_output_contains=(
            f"bcftools {settings.bcftools_version}\nUsing htslib {settings.htslib_version}"
        ),
        supported_operations=("validate", "normalize", "sort", "index", "convert", "split_multiallelic"),
        runtime_image_digest=environment.profile_json.get("runtime_image_digest"),
        runtime_path=tuple(
            item for item in dict.fromkeys((str(executable.parent), "/usr/bin", "/bin"))
            if Path(item).is_dir()
        ),
    )
    inputs = tuple(
        InputArtifact(
            name=f"input-{index}:{path.name}",
            path=str(path.resolve(strict=True)),
            sha256=sha256_file(path),
        )
        for index, path in enumerate(input_paths)
    )
    outputs = tuple(
        OutputArtifact(name=path.name, path=str(path.absolute()))
        for path in output_paths
    )
    stable_argv = list(command[1:])
    replacements = [(str(workspace), "$WORKSPACE")]
    replacements.extend((str(path), f"$INPUT:{path.name}") for path in input_paths)
    replacements.extend((str(path), f"$OUTPUT:{path.name}") for path in output_paths)
    for source, target in sorted(replacements, key=lambda item: len(item[0]), reverse=True):
        stable_argv = [value.replace(source, target) for value in stable_argv]
    canonical_material = {
        "analysis_id": str(persistent_execution.analysis_id),
        "workflow_id": workflow_id,
        "operation": operation,
        "argv": stable_argv,
        "inputs": [(item.name, item.sha256) for item in inputs],
        "outputs": [item.name for item in outputs],
    }
    execution_id = execution_id_override or hashlib.sha256(
        json.dumps(canonical_material, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:32]
    request = ToolExecutionRequest(
        execution_id=execution_id,
        organization_id=str(persistent_execution.organization_id),
        workflow_id=workflow_id,
        operation=operation,
        argv=tuple(command[1:]),
        workspace=str(workspace.resolve(strict=True)),
        inputs=inputs,
        outputs=outputs,
        timeout_seconds=timeout_seconds,
    )
    result = persistent_execution.execute(profile, request)
    return subprocess.CompletedProcess(
        args=command, returncode=result.result.provenance.exit_code,
        stdout=result.result.stdout, stderr=result.result.stderr,
    )


def has_multiallelic_records(path: str | Path) -> bool:
    import gzip

    p = Path(path)
    opener = gzip.open if p.name.lower().endswith((".gz", ".bgz")) else open
    with opener(p, "rt", encoding="utf-8-sig") as fh:
        for line in fh:
            if not line or line.startswith("#"):
                continue
            fields = line.rstrip("\n").split("\t")
            if len(fields) >= 5 and "," in fields[4]:
                return True
    return False


def split_multiallelic_vcf(
    input_path: str | Path,
    output_path: str | Path,
    *,
    persistent_execution=None,
    workflow_id: str = "normalize",
) -> dict:
    """
    Split multiallelic records into biallelic records without doing reference-aware
    normalization. bcftools performs genotype/allele bookkeeping; SIRALOOM's
    Ensembl-backed normalizer remains responsible for reference validation and
    left-alignment.

    This deliberately does not use -f: bcftools requires a local FASTA for
    reference-aware normalization, while SIRALOOM currently uses Ensembl REST.
    """
    from backend.app.config import settings
    executable = settings.bcftools_executable
    if not bcftools_available(executable):
        raise VCFToolError(
            "bcftools is required to split multiallelic VCF records in the deployed "
            "normalization pipeline."
        )

    input_path = Path(input_path)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    command = [
        executable, "norm", "--no-version", "-m", "-any", "-N", "-Ov",
        "--multi-overlaps", ".",
        "-o", str(output_path), str(input_path),
    ]
    completed = _run_bcftools_command(
        command,
        persistent_execution=persistent_execution,
        workflow_id=workflow_id,
        operation="split_multiallelic",
        workspace=output_path.parent,
        input_paths=[input_path],
        output_paths=[output_path],
        timeout_seconds=300,
    )
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "unknown bcftools error").strip()
        raise VCFToolError(f"bcftools could not split the multiallelic VCF: {detail}")

    from backend.app.config import settings
    return {
        "tool": "bcftools",
        "tool_version": settings.bcftools_version,
        "htslib_version": settings.htslib_version,
        "bcftools_profile_id": settings.bcftools_profile_id,
        "operation": "split_multiallelic",
        "command": " ".join(command),
        "multiallelic_mode": MULTIALLELIC_POLICY,
        "multiallelic_overlap_policy": MULTIALLELIC_OVERLAP_POLICY,
        "stderr": (completed.stderr or "").strip(),
        "tool_execution_record_ids": (
            [str(item) for item in persistent_execution.execution_record_ids]
            if persistent_execution is not None else []
        ),
    }



def _validate_vcf_index_record_counts(
    vcf_path: Path,
    *,
    bcftools_executable: str,
    timeout_seconds: int,
    persistent_execution=None,
    workflow_id: str = "normalize",
    workspace: Path | None = None,
) -> dict:
    """Verify indexed per-contig record streams against the staged BGZF file.

    Per-contig counts alone cannot detect an index whose offsets resolve to
    different records with the same count. This check compares SHA-256 digests
    of the exact record-line streams returned by indexed BCFtools queries with
    sequential BGZF scans. Query output is streamed to temporary files so
    WES/WGS-scale VCFs are not accumulated in process memory.
    """
    execution_workspace = workspace or vcf_path.parent
    try:
        stats = _run_bcftools_command(
            [bcftools_executable, "index", "--stats", str(vcf_path)],
            persistent_execution=persistent_execution,
            workflow_id=workflow_id,
            operation="validate",
            workspace=execution_workspace,
            input_paths=[vcf_path],
            output_paths=[],
            timeout_seconds=max(1, int(timeout_seconds)),
        )
    except subprocess.TimeoutExpired as exc:
        raise VCFToolUnavailable("Timed out while validating VCF index record counts.") from exc
    except OSError as exc:
        raise VCFToolUnavailable(f"Unable to execute VCF index validation: {exc}") from exc

    if stats.returncode != 0:
        detail = (stats.stderr or stats.stdout or "unknown VCF index statistics error").strip()
        raise VCFToolError(f"VCF index record-count validation failed: {detail}")

    indexed_counts: dict[str, int] = {}
    for line in (stats.stdout or "").splitlines():
        fields = line.split("\t")
        if len(fields) != 3:
            raise VCFToolError("VCF index statistics returned a malformed contig row.")
        contig, contig_length, record_count = fields
        if contig_length != ".":
            try:
                parsed_length = int(contig_length)
            except ValueError as exc:
                raise VCFToolError("VCF index statistics returned an invalid contig length.") from exc
            if parsed_length < 0:
                raise VCFToolError("VCF index statistics returned an invalid contig length.")
        try:
            count = int(record_count)
        except ValueError as exc:
            raise VCFToolError("VCF index statistics returned a non-integer record count.") from exc
        if not contig or count < 0 or contig in indexed_counts:
            raise VCFToolError("VCF index statistics returned invalid or duplicate contig counts.")
        indexed_counts[contig] = count

    sequential: dict[str, dict[str, object]] = {}
    try:
        with gzip.open(vcf_path, "rt", encoding="utf-8", newline="") as handle:
            for line in handle:
                if not line or line.startswith("#"):
                    continue
                contig = line.split("\t", 1)[0]
                if not contig:
                    raise VCFToolError("Sequential VCF scan found a record with an empty contig.")
                state = sequential.setdefault(contig, {"count": 0, "digest": hashlib.sha256()})
                state["count"] = int(state["count"]) + 1
                # Compare record content, not container-specific newline style.
                # Valid VCF streams may use CRLF while indexed BCFtools output
                # is emitted with LF; canonicalize line endings on both paths.
                state["digest"].update(line.rstrip("\r\n").encode("utf-8") + b"\n")
    except (OSError, EOFError, UnicodeDecodeError) as exc:
        raise VCFToolError(f"Cannot read staged BGZF VCF for index concordance: {exc}") from exc

    sequential_counts = {contig: int(state["count"]) for contig, state in sequential.items()}
    if indexed_counts != sequential_counts:
        raise VCFToolError(
            "VCF index and staged VCF record counts disagree by contig: "
            f"index={indexed_counts!r}, sequential={sequential_counts!r}"
        )

    indexed_digests: dict[str, str] = {}
    for contig in sorted(sequential):
        digest = hashlib.sha256()
        count = 0
        if persistent_execution is None:
            # Preserve the original streaming stdout path for callers without a
            # registered execution environment.
            with tempfile.TemporaryFile(mode="w+b") as query_output, tempfile.TemporaryFile(mode="w+b") as query_error:
                try:
                    queried = subprocess.run(
                        [
                            bcftools_executable, "view", "--no-header",
                            "--regions-overlap", "0", "--regions", contig, str(vcf_path),
                        ],
                        stdout=query_output,
                        stderr=query_error,
                        timeout=max(1, int(timeout_seconds)),
                        check=False,
                    )
                except subprocess.TimeoutExpired as exc:
                    raise VCFToolError(
                        f"Timed out while querying index-backed records for contig {contig!r}."
                    ) from exc
                except OSError as exc:
                    raise VCFToolUnavailable(
                        f"Unable to execute index-backed query for contig {contig!r}: {exc}"
                    ) from exc
                if queried.returncode != 0:
                    query_error.seek(0)
                    detail = query_error.read().decode("utf-8", errors="replace").strip()
                    raise VCFToolError(
                        f"index-backed record query failed for contig {contig!r}: "
                        f"{detail or 'unknown bcftools view error'}"
                    )
                query_output.seek(0)
                query_lines = query_output
                for raw_line in query_lines:
                    if not raw_line or raw_line.startswith(b"#"):
                        continue
                    fields = raw_line.split(b"\t", 1)
                    if not fields or fields[0].decode("utf-8", errors="replace") != contig:
                        raise VCFToolError(
                            f"index-backed query for contig {contig!r} returned a record from another contig."
                        )
                    digest.update(raw_line.rstrip(b"\r\n") + b"\n")
                    count += 1
        else:
            with tempfile.TemporaryDirectory(
                prefix=f".siraloom-index-query-{contig}-",
                dir=str(execution_workspace),
            ) as query_dir:
                query_path = Path(query_dir) / "indexed-query.vcf"
                query_command = [
                    bcftools_executable, "view", "--no-header",
                    "--regions-overlap", "0", "--regions", contig,
                    "-o", str(query_path), str(vcf_path),
                ]
                try:
                    queried = _run_bcftools_command(
                        query_command,
                        persistent_execution=persistent_execution,
                        workflow_id=workflow_id,
                        operation="validate",
                        workspace=Path(query_dir),
                        input_paths=[vcf_path],
                        output_paths=[query_path],
                        timeout_seconds=max(1, int(timeout_seconds)),
                    )
                except subprocess.TimeoutExpired as exc:
                    raise VCFToolError(
                        f"Timed out while querying index-backed records for contig {contig!r}."
                    ) from exc
                except OSError as exc:
                    raise VCFToolUnavailable(
                        f"Unable to execute index-backed query for contig {contig!r}: {exc}"
                    ) from exc
                if queried.returncode != 0:
                    detail = (queried.stderr or queried.stdout or "unknown bcftools view error").strip()
                    raise VCFToolError(
                        f"index-backed record query failed for contig {contig!r}: {detail}"
                    )
                with query_path.open("rb") as query_output:
                    for raw_line in query_output:
                        if not raw_line or raw_line.startswith(b"#"):
                            continue
                        fields = raw_line.split(b"\t", 1)
                        if not fields or fields[0].decode("utf-8", errors="replace") != contig:
                            raise VCFToolError(
                                f"index-backed query for contig {contig!r} returned a record from another contig."
                            )
                        digest.update(raw_line.rstrip(b"\r\n") + b"\n")
                        count += 1
        if count != sequential_counts[contig]:
            raise VCFToolError(
                f"index-backed query count mismatch for contig {contig!r}: "
                f"indexed={count}, sequential={sequential_counts[contig]}."
            )
        expected_digest = sequential[contig]["digest"].hexdigest()
        actual_digest = digest.hexdigest()
        if actual_digest != expected_digest:
            raise VCFToolError(
                f"index-backed query records disagree with the sequential VCF stream for contig {contig!r}."
            )
        indexed_digests[contig] = actual_digest
    return {
        "method": "INDEXED_QUERY_SHA256_VS_SEQUENTIAL_BGZF_SCAN",
        "records": sum(sequential_counts.values()),
        "contigs": len(sequential_counts),
        "indexed_query_contigs_verified": len(indexed_digests),
        "indexed_query_records_verified": sum(sequential_counts.values()),
    }

def validate_vcf_index_concordance(
    vcf_path: str | Path,
    *,
    expected_bcftools_version: str | None = None,
    timeout_seconds: int = 120,
    bcftools_executable: str | None = None,
    persistent_execution=None,
    workflow_id: str = "artifact-validation",
) -> dict:
    """Validate an uploaded TBI/CSI index against the exact adjacent BGZF VCF.

    The index must be staged beside the VCF using the canonical .tbi or .csi
    suffix. Per-contig counts and indexed record-line SHA-256 digests are
    compared with a sequential BGZF scan, so a valid magic header or a
    same-count stale index cannot be mistaken for a matching index.
    """
    path = Path(vcf_path)
    if not path.is_file() or not path.name.lower().endswith((".vcf.gz", ".vcf.bgz")):
        raise VCFToolError("Index concordance requires an existing BGZF-compressed VCF.")
    compression = inspect_vcf_compression(path)
    if compression["format"] != "BGZF":
        raise VCFToolError(
            "The VCF is a valid ordinary gzip stream, not BGZF. It can be read "
            "sequentially, but TBI/CSI random-access index concordance is not applicable."
        )
    csi_path = Path(str(path) + ".csi")
    tbi_path = Path(str(path) + ".tbi")
    candidates = [candidate for candidate in (csi_path, tbi_path) if candidate.is_file()]
    if not candidates:
        raise VCFToolError(
            "The BGZF VCF passed block and EOF integrity checks but has no adjacent "
            "TBI or CSI index; sequential reading remains possible, random access is unavailable."
        )
    if len(candidates) != 1:
        raise VCFToolError(
            "Both TBI and CSI indexes are present; exactly one governed index is required."
        )
    index_type = "CSI" if candidates[0] == csi_path else "TBI"

    from backend.app.config import settings
    configured_executable = bcftools_executable or settings.bcftools_executable
    executable = shutil.which(configured_executable)
    if executable is None:
        raise VCFToolUnavailable("bcftools is required to verify an uploaded VCF index.")
    try:
        if persistent_execution is None:
            version_result = subprocess.run(
                [executable, "--version"],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
        else:
            version_result = _run_bcftools_command(
                [executable, "--version"],
                persistent_execution=persistent_execution,
                workflow_id=workflow_id,
                operation="validate",
                workspace=path.parent,
                input_paths=[],
                output_paths=[],
                timeout_seconds=30,
                execution_id_override=f"bcftools-index-version-{uuid4().hex}",
            )
    except subprocess.TimeoutExpired as exc:
        raise VCFToolUnavailable("Timed out while checking the bcftools version for index validation.") from exc
    except OSError as exc:
        raise VCFToolUnavailable(f"Unable to execute bcftools for index validation: {exc}") from exc
    if version_result.returncode != 0:
        detail = (
            version_result.stderr or version_result.stdout or "unknown bcftools error"
        ).strip()
        raise VCFToolUnavailable(f"Unable to determine bcftools version for index validation: {detail}")
    version_line = next(
        (line.strip() for line in version_result.stdout.splitlines() if line.strip()),
        "unknown",
    )
    detected_version = (
        version_line.split()[1]
        if len(version_line.split()) > 1 and version_line.split()[0] == "bcftools"
        else None
    )
    expected_bcftools_version = expected_bcftools_version or settings.bcftools_version
    expected_bcftools_version = expected_bcftools_version or settings.bcftools_version
    if expected_bcftools_version and detected_version != expected_bcftools_version:
        raise VCFToolUnavailable(
            "bcftools version mismatch during VCF index validation: "
            f"expected {expected_bcftools_version}, found {detected_version or version_line}"
        )
    htslib_line = next(
        (line.strip() for line in version_result.stdout.splitlines() if "htslib" in line.lower()),
        None,
    )
    detected_htslib_version = htslib_line.split()[-1] if htslib_line else None
    if not detected_htslib_version or detected_htslib_version != settings.htslib_version:
        raise VCFToolUnavailable(
            "HTSlib version mismatch during VCF index validation: "
            f"expected {settings.htslib_version}, found {detected_htslib_version or 'unknown'}"
        )

    concordance = _validate_vcf_index_record_counts(
        path,
        bcftools_executable=executable,
        timeout_seconds=timeout_seconds,
        persistent_execution=persistent_execution,
        workflow_id=workflow_id,
        workspace=path.parent,
    )
    return {
        "status": "VALIDATED",
        "compression": compression,
        "index_type": index_type,
        "tool": "bcftools",
        "tool_version": version_line,
        "expected_tool_version": expected_bcftools_version,
        "htslib_version": detected_htslib_version,
        "expected_htslib_version": settings.htslib_version,
        "bcftools_profile_id": settings.bcftools_profile_id,
        "concordance": concordance,
    }


def _validate_source_child_reconciliation(source_path: Path, normalized_path: Path) -> dict:
    """Validate one-to-one source-ALT mapping for normalized sequence children.

    The router embeds an immutable source-record payload in SIRALOOM_SOURCE.
    BCFtools' SIRALOOM_ORIG tag identifies the selected ALT in the prepared
    pre-normalization record. These two tags are reconciled so wildcard trimming
    cannot silently shift source ALT indexes.
    """
    def open_text(path: Path):
        return gzip.open(path, "rt", encoding="utf-8-sig") if path.name.lower().endswith((".gz", ".bgz")) else path.open("r", encoding="utf-8-sig")

    def info_tag(fields: list[str], tag: str) -> str | None:
        values = [
            item[len(tag) + 1:]
            for item in fields[7].split(";")
            if item.startswith(tag + "=")
        ]
        if len(values) > 1:
            raise VCFToolError(f"Record contains duplicate {tag} INFO tags.")
        return values[0] if values else None

    def decode_source_payload(value: str) -> dict:
        try:
            padded = value + ("=" * (-len(value) % 4))
            payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise VCFToolError("SIRALOOM_SOURCE contains an invalid source payload.") from exc
        if not isinstance(payload, dict) or payload.get("schema_version") != "1":
            raise VCFToolError("SIRALOOM_SOURCE payload has an unsupported schema.")
        return payload

    source_header = None
    with open_text(source_path) as handle:
        for raw in handle:
            line = raw.rstrip("\r\n")
            if line.startswith("##INFO=<ID=SIRALOOM_SOURCE,"):
                source_header = line
                break
            if line.startswith("#CHROM\t"):
                break
    if source_header is None:
        with open_text(source_path) as handle:
            for raw in handle:
                line = raw.rstrip("\r\n")
                if not line.startswith("#") and "SIRALOOM_SOURCE=" in line:
                    raise VCFToolError(
                        "SIRALOOM_SOURCE record tag is present without its header definition."
                    )
        return {
            "status": "NOT_PROVIDED",
            "method": "SIRALOOM_SOURCE_TAG_ABSENT",
            "source_records": None,
            "expected_child_records": None,
            "normalized_child_records": None,
            "balanced": None,
        }
    if source_header != SOURCE_RECORD_TAG_HEADER:
        raise VCFToolError("SIRALOOM_SOURCE header does not match the SIRALOOM contract.")

    expected: dict[int, dict] = {}
    with open_text(source_path) as handle:
        for raw in handle:
            line = raw.rstrip("\r\n")
            if line.startswith("##INFO=<ID=SIRALOOM_SOURCE,"):
                continue
            if line.startswith("#"):
                continue
            fields = line.split("\t")
            if len(fields) < 8:
                raise VCFToolError("Source-mapped VCF contains a malformed record.")
            value = info_tag(fields, SOURCE_RECORD_TAG)
            if value is None:
                raise VCFToolError("Source-mapped VCF record is missing SIRALOOM_SOURCE.")
            payload = decode_source_payload(value)
            try:
                source_index = int(payload["source_record_index"])
                source_alt_count = int(payload["source_alt_count"])
                expected_indexes = payload["normalized_alt_source_indexes"]
                source_hash = payload["source_record_sha256"]
            except (KeyError, TypeError, ValueError) as exc:
                raise VCFToolError("SIRALOOM_SOURCE payload is missing required source identity fields.") from exc
            if (
                source_index < 1
                or source_alt_count != len(fields[4].split(","))
                or not isinstance(expected_indexes, list)
                or not all(isinstance(index, int) and not isinstance(index, bool) for index in expected_indexes)
                or not re.fullmatch(r"[0-9a-f]{64}", str(source_hash))
            ):
                raise VCFToolError("SIRALOOM_SOURCE payload does not match its source VCF record.")
            source_alts = fields[4].split(",")
            actual_indexes = [
                index
                for index, alternate in enumerate(source_alts, start=1)
                if alternate not in GVCF_WILDCARD_ALLELES
            ]
            if expected_indexes != actual_indexes or not actual_indexes:
                raise VCFToolError("SIRALOOM_SOURCE ALT-index mapping is inconsistent with source alleles.")
            if source_index in expected:
                raise VCFToolError("SIRALOOM_SOURCE contains a duplicate source record index.")
            info_items = fields[7].split(";")
            if not info_items[-1].startswith(SOURCE_RECORD_TAG + "="):
                raise VCFToolError("SIRALOOM_SOURCE must be the final INFO field for integrity verification.")
            original_info_items = info_items[:-1]
            fields[7] = ";".join(original_info_items) if original_info_items else "."
            original_record = "\t".join(fields)
            if hashlib.sha256(original_record.encode("utf-8")).hexdigest() != source_hash:
                raise VCFToolError("SIRALOOM_SOURCE source-record SHA-256 does not match the original record.")
            expected[source_index] = {
                "payload": payload,
                "chrom": fields[0],
                "pos": fields[1],
                "ref": fields[3],
                "alt_indexes": actual_indexes,
                "prepared_alt_values": [source_alts[index - 1] for index in actual_indexes],
            }

    if not expected:
        raise VCFToolError("Source-to-normalized reconciliation requires tagged source records.")

    observed: set[tuple[int, int]] = set()
    normalized_count = 0
    with open_text(normalized_path) as handle:
        for raw in handle:
            line = raw.rstrip("\r\n")
            if not line or line.startswith("#"):
                continue
            fields = line.split("\t")
            if len(fields) < 8:
                raise VCFToolError("Normalized VCF contains a malformed record during source reconciliation.")
            source_value = info_tag(fields, SOURCE_RECORD_TAG)
            original_value = info_tag(fields, ORIGINAL_RECORD_TAG)
            if source_value is None or original_value is None:
                raise VCFToolError("Normalized child is missing required source ALT mapping tags.")
            payload = decode_source_payload(source_value)
            try:
                source_index = int(payload["source_record_index"])
            except (KeyError, TypeError, ValueError) as exc:
                raise VCFToolError("Normalized child has an invalid source record index.") from exc
            source = expected.get(source_index)
            if source is None or payload != source["payload"]:
                raise VCFToolError("Normalized child source identity does not match the routed source record.")
            try:
                original_fields = original_value.split("|", 4)
                if len(original_fields) != 5:
                    raise ValueError("expected five source mapping fields")
                prepared_alts = original_fields[3].split(",")
                used_alt_index = int(original_fields[4])
                if (
                    original_fields[0] != source["chrom"]
                    or original_fields[1] != source["pos"]
                    or original_fields[2] != source["ref"]
                    or prepared_alts != source["prepared_alt_values"]
                    or used_alt_index < 1
                    or used_alt_index > len(prepared_alts)
                ):
                    raise ValueError(
                        "source CHROM/POS/REF, ALT list, or selected ALT index disagrees with source mapping"
                    )
            except ValueError as exc:
                raise VCFToolError("SIRALOOM_ORIG contains an invalid source ALT mapping.") from exc
            mapping = (source_index, source["alt_indexes"][used_alt_index - 1])
            if mapping in observed:
                raise VCFToolError("Multiple normalized children map to the same source ALT.")
            observed.add(mapping)
            normalized_count += 1

    expected_mappings = {
        (source_index, alt_index)
        for source_index, source in expected.items()
        for alt_index, alternate in zip(source["alt_indexes"], source["prepared_alt_values"], strict=True)
        if is_sequence_allele(alternate)
    }
    if observed != expected_mappings:
        missing = sorted(expected_mappings - observed)
        unexpected = sorted(observed - expected_mappings)
        raise VCFToolError(
            "Source-to-normalized ALT reconciliation failed: "
            f"missing={missing!r}, unexpected={unexpected!r}"
        )

    return {
        "status": "VALIDATED",
        "method": "IMMUTABLE_SOURCE_PAYLOAD_VS_BCFTOOLS_OLD_RECORD_ALT_MAPPING",
        "source_records": len(expected),
        "expected_child_records": len(expected_mappings),
        "normalized_child_records": normalized_count,
        "source_alt_mappings": len(observed),
        "balanced": True,
    }


@lru_cache(maxsize=64)
def _sha256_file_cached(
    path_string: str,
    device: int,
    inode: int,
    size_bytes: int,
    mtime_ns: int,
    ctime_ns: int,
) -> str:
    """Cache a digest only for one exact filesystem identity."""
    path = Path(path_string)
    before = path.stat()
    before_identity = (
        before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns
    )
    if before_identity != (device, inode, size_bytes, mtime_ns, ctime_ns):
        raise VCFToolError(f"Reference artifact changed before hashing: {path}")
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    after = path.stat()
    after_identity = (
        after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns
    )
    if after_identity != before_identity:
        raise VCFToolError(f"Reference artifact changed while hashing: {path}")
    return digest.hexdigest()


def _sha256_file(path: Path) -> str:
    """Hash a reference artifact, caching only while its filesystem identity is unchanged."""
    resolved = path.resolve()
    stat = resolved.stat()
    return _sha256_file_cached(
        str(resolved),
        stat.st_dev,
        stat.st_ino,
        stat.st_size,
        stat.st_mtime_ns,
        stat.st_ctime_ns,
    )


def _validate_gzi_index(gzi_path: Path, bgzf_path: Path) -> dict:
    """Validate the BGZF .gzi binary structure and monotonic block offsets."""
    try:
        raw_size = gzi_path.stat().st_size
        bgzf_size = bgzf_path.stat().st_size
        with gzi_path.open("rb") as handle:
            header = handle.read(8)
            if len(header) != 8:
                raise VCFToolError(f"BGZF index is truncated: {gzi_path}")
            entry_count = struct.unpack("<Q", header)[0]
            expected_size = 8 + entry_count * 16
            if raw_size != expected_size:
                raise VCFToolError(
                    f"BGZF index has invalid length: expected {expected_size} bytes, found {raw_size}: {gzi_path}"
                )
            previous_compressed = 0
            previous_uncompressed = 0
            for entry_number in range(entry_count):
                pair = handle.read(16)
                if len(pair) != 16:
                    raise VCFToolError(f"BGZF index entry {entry_number} is truncated: {gzi_path}")
                compressed_offset, uncompressed_offset = struct.unpack("<QQ", pair)
                if (
                    compressed_offset <= previous_compressed
                    or compressed_offset >= bgzf_size
                    or uncompressed_offset <= previous_uncompressed
                ):
                    raise VCFToolError(
                        f"BGZF index offsets are non-monotonic or out of bounds at entry {entry_number}: {gzi_path}"
                    )
                previous_compressed = compressed_offset
                previous_uncompressed = uncompressed_offset
    except OSError as exc:
        raise VCFToolError(f"Unable to validate BGZF index {gzi_path}: {exc}") from exc
    return {"entry_count": entry_count, "size_bytes": raw_size}


def _reference_artifact_identity(reference_fasta: Path) -> dict:
    """Attest the exact FASTA and index files used for normalization."""
    artifacts = {
        "fasta": reference_fasta,
        "fai": Path(str(reference_fasta) + ".fai"),
    }
    if reference_fasta.name.lower().endswith((".gz", ".bgz")):
        artifacts["gzi"] = Path(str(reference_fasta) + ".gzi")

    if "gzi" in artifacts:
        _validate_gzi_index(artifacts["gzi"], reference_fasta)

    identity_artifacts: dict[str, dict] = {}
    for role, artifact_path in artifacts.items():
        if not artifact_path.is_file():
            sidecar = "FASTA index" if role == "fai" else "BGZF FASTA index" if role == "gzi" else "reference FASTA"
            raise VCFToolError(
                f"Required {sidecar} artifact is missing or empty: {artifact_path}"
            )
        try:
            before = artifact_path.stat()
            if before.st_size <= 0:
                sidecar = "FASTA index" if role == "fai" else "BGZF FASTA index" if role == "gzi" else "reference FASTA"
                raise VCFToolError(
                    f"Required {sidecar} artifact is missing or empty: {artifact_path}"
                )
            digest = _sha256_file(artifact_path)
            after = artifact_path.stat()
        except OSError as exc:
            raise VCFToolError(f"Unable to attest reference artifact {artifact_path}: {exc}") from exc
        if (
            before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns
        ) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns
        ):
            raise VCFToolError(f"Reference artifact changed while being attested: {artifact_path}")
        identity_artifacts[role] = {
            "path": str(artifact_path.resolve()),
            "size_bytes": after.st_size,
            "sha256": digest,
        }
    return {
        "method": "SHA256_REFERENCE_FASTA_AND_INDEX_ARTIFACTS",
        "artifacts": identity_artifacts,
    }


def _strip_vcf45_number_m_format_fields(
    source_vcf_path: Path,
    normalized_path: Path,
    destination_path: Path,
    source_only_format_fields: list[str] | None = None,
) -> list[str]:
    """Remove Number=M FORMAT values from the per-ALT artifact.

    BCFtools 1.25 preserves Number=M values when splitting a multiallelic
    record, although the emitted GT and ALT representation changes. Those
    values are therefore not safe to publish as if they described each
    normalized child. The immutable source VCF remains authoritative; this
    transform removes Number=M values and their header declarations from the
    derived small-variant artifact and records the source-only policy.
    """
    source_file_opener = gzip.open if source_vcf_path.name.lower().endswith((".gz", ".bgz")) else open
    try:
        with source_file_opener(source_vcf_path, "rt", encoding="utf-8-sig") as header_handle:
            source_fileformat_header = header_handle.readline().rstrip("\r\n")
    except OSError as exc:
        raise VCFToolError(f"Unable to inspect source VCF fileformat before Number=M handling: {exc}") from exc
    if source_fileformat_header != "##fileformat=VCFv4.5":
        return []
    if source_only_format_fields is not None and not source_only_format_fields:
        return []

    normalized_file_opener = gzip.open if normalized_path.name.lower().endswith((".gz", ".bgz")) else open

    source_only_fields: set[str] = set(source_only_format_fields or [])
    fileformat = "VCFv4.5"
    if source_only_format_fields is None:
        try:
            with source_file_opener(source_vcf_path, "rt", encoding="utf-8-sig") as source_handle:
                for line_no, raw in enumerate(source_handle, 1):
                    line = raw.rstrip("\r\n")
                    if line.startswith("##FORMAT="):
                        identifier, definition = _parse_field_definition(
                            line, "FORMAT", line_no, "VCFv4.5"
                        )
                        if definition["Number"] == "M":
                            source_only_fields.add(identifier)
                    elif line and not line.startswith("#"):
                        fields = line.split("\t")
                        if len(fields) > 8:
                            source_only_fields.update(
                                key for key in fields[8].split(":")
                                if _base_modification_field_kind(key) is not None
                            )
        except (OSError, StrictVCFValidationError) as exc:
            raise VCFToolError(
                f"Unable to discover source VCFv4.5 Number=M FORMAT fields: {exc}"
            ) from exc
    policy_line = (
        "##SIRALOOM_SOURCE_ONLY_FORMAT_FIELDS_POLICY="
        "VCFv4.5_Number_M_fields_are_retained_in_immutable_source_VCF_and_omitted_from_normalized_small_variant_artifact"
    )

    try:
        with normalized_file_opener(normalized_path, "rt", encoding="utf-8-sig") as input_handle, destination_path.open(
            "w", encoding="utf-8", newline=""
        ) as output_handle:
            for line_no, raw in enumerate(input_handle, 1):
                line = raw.rstrip("\r\n")
                if line.startswith("##FORMAT="):
                    try:
                        identifier, definition = _parse_field_definition(
                            line, "FORMAT", line_no, "VCFv4.5"
                        )
                    except StrictVCFValidationError as exc:
                        raise VCFToolError(
                            f"Cannot inspect VCFv4.5 FORMAT definition at line {line_no}: {exc}"
                        ) from exc
                    if definition["Number"] == "M":
                        source_only_fields.add(identifier)
                        continue
                if line.startswith("#CHROM"):
                    if fileformat == "VCFv4.5":
                        output_handle.write(policy_line + "\n")
                    output_handle.write(line + "\n")
                    continue
                if line.startswith("#"):
                    output_handle.write(line + "\n")
                    continue

                fields = line.split("\t")
                if len(fields) >= 10:
                    format_keys = fields[8].split(":")
                    implicit_fields = {
                        key
                        for key in format_keys
                        if _base_modification_field_kind(key) is not None
                    }
                    source_only_fields.update(implicit_fields)
                    removed_fields = {
                        key for key in format_keys if key in source_only_fields
                    }
                    if removed_fields:
                        retained_indexes = [
                            index
                            for index, key in enumerate(format_keys)
                            if key not in removed_fields
                        ]
                        retained_keys = [
                            key for key in format_keys if key not in removed_fields
                        ]
                        fields[8] = ":".join(retained_keys) if retained_keys else "."
                        for sample_index in range(9, len(fields)):
                            sample_values = fields[sample_index].split(":")
                            retained_values = [
                                sample_values[index] if index < len(sample_values) else "."
                                for index in retained_indexes
                            ]
                            fields[sample_index] = (
                                ":".join(retained_values) if retained_values else "."
                            )
                output_handle.write("\t".join(fields) + "\n")
    except OSError as exc:
        raise VCFToolError(
            f"Unable to create source-only Number=M normalized VCF: {exc}"
        ) from exc

    if fileformat != "VCFv4.5" or not source_only_fields:
        destination_path.unlink(missing_ok=True)
        return []
    return sorted(source_only_fields)


def normalize_vcf_with_bcftools(
    input_path: str | Path,
    output_path: str | Path,
    *,
    reference_fasta: str | Path,
    persistent_execution=None,
    workflow_id: str = "normalize",
    expected_bcftools_version: str | None = None,
    source_only_format_fields: list[str] | None = None,
    timeout_seconds: int = 1800,
    preserve_existing_source_mapping: bool = False,
    bcftools_executable: str | None = None,
) -> dict:
    """Normalize, sort, and VCF-index a VCF before publishing either output.

    All expensive work occurs in a private directory on the destination
    filesystem. Existing output and index files remain untouched until
    normalization, sorting, and indexing have all succeeded.
    """
    from backend.app.config import settings
    bcftools_executable = bcftools_executable or settings.bcftools_executable
    expected_bcftools_version = expected_bcftools_version or settings.bcftools_version
    expected_htslib_version = settings.htslib_version
    if not bcftools_available(bcftools_executable):
        raise VCFToolError("bcftools is required for SIRALOOM reference-aware VCF normalization.")
    input_path = Path(input_path)
    output_path = Path(output_path)
    reference_fasta = Path(reference_fasta)
    if not input_path.is_file():
        raise VCFToolError(f"VCF input does not exist: {input_path}")
    if not reference_fasta.is_file():
        raise VCFToolError(f"Reference FASTA does not exist: {reference_fasta}")
    reference_identity_before = _reference_artifact_identity(reference_fasta)
    if output_path.suffixes[-2:] != [".vcf", ".gz"]:
        raise VCFToolError("Canonical normalized VCF output must use the .vcf.gz filename extension.")
    has_existing_source_mapping = _reject_original_record_tag_collision(
        input_path, allow_existing=preserve_existing_source_mapping
    )
    if has_existing_source_mapping:
        _validate_existing_source_genotype_fields(input_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    index_path = Path(str(output_path) + ".csi")

    try:
        if persistent_execution is None:
            version_result = subprocess.run(
                [bcftools_executable, "--version"],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
        else:
            version_result = _run_bcftools_command(
                [bcftools_executable, "--version"],
                persistent_execution=persistent_execution,
                workflow_id=workflow_id,
                operation="validate",
                workspace=output_path.parent,
                input_paths=[],
                output_paths=[],
                timeout_seconds=30,
                execution_id_override=f"bcftools-normalize-version-{uuid4().hex}",
            )
    except subprocess.TimeoutExpired as exc:
        raise VCFToolError("Timed out while checking the bcftools version.") from exc
    except OSError as exc:
        raise VCFToolError(f"Unable to execute bcftools: {exc}") from exc
    if version_result.returncode != 0:
        detail = (version_result.stderr or version_result.stdout or "unknown bcftools error").strip()
        raise VCFToolError(f"Unable to determine bcftools version: {detail}")
    version_line = next((line.strip() for line in version_result.stdout.splitlines() if line.strip()), "unknown")
    detected_version = version_line.split()[1] if len(version_line.split()) > 1 and version_line.split()[0] == "bcftools" else None
    if expected_bcftools_version and detected_version != expected_bcftools_version:
        raise VCFToolError(f"bcftools version mismatch: expected {expected_bcftools_version}, found {detected_version or version_line}")
    htslib_line = next(
        (line.strip() for line in version_result.stdout.splitlines() if "htslib" in line.lower()),
        None,
    )
    detected_htslib_version = htslib_line.split()[-1] if htslib_line else None
    if not detected_htslib_version or detected_htslib_version != expected_htslib_version:
        raise VCFToolError(
            f"HTSlib version mismatch: expected {expected_htslib_version}, "
            f"found {detected_htslib_version or 'unknown'}"
        )

    timeout = max(1, int(timeout_seconds))
    with tempfile.TemporaryDirectory(
        prefix=f".{output_path.name}.siraloom-",
        dir=str(output_path.parent),
    ) as work_dir:
        work = Path(work_dir)
        normalized_path = work / "normalized.vcf.gz"
        sorted_path = work / "sorted.vcf.gz"
        staged_index_path = Path(str(sorted_path) + ".csi")
        normalized_stderr = ""
        view_stderr = ""
        sorted_stderr = ""
        indexed_stderr = ""

        # ``view -A`` is available in the pinned 1.25 release. The router only
        # places records here when the GVCF wildcard is provably uncalled.
        prepared_path = work / "prepared.vcf.gz"
        view_command = [
            bcftools_executable, "view", "--no-version", "-A", "-Oz",
            "-o", str(prepared_path), str(input_path),
        ]
        try:
            viewed = _run_bcftools_command(
                view_command, persistent_execution=persistent_execution,
                workflow_id=workflow_id, operation="normalize", workspace=work,
                input_paths=[input_path], output_paths=[prepared_path], timeout_seconds=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise VCFToolError(f"bcftools GVCF wildcard preparation timed out after {timeout}s.") from exc
        except OSError as exc:
            raise VCFToolError(f"Unable to execute bcftools GVCF wildcard preparation: {exc}") from exc
        view_stderr = (viewed.stderr or "").strip()
        if viewed.returncode != 0:
            detail = (viewed.stderr or viewed.stdout or "unknown bcftools view error").strip()
            raise VCFToolError(f"bcftools could not remove unseen GVCF wildcard alleles: {detail}")
        if not prepared_path.is_file() or prepared_path.stat().st_size == 0:
            raise VCFToolError("bcftools reported success but produced no prepared VCF.")

        provenance_input = prepared_path
        header_injection = None
        if not has_existing_source_mapping:
            provenance_input = work / "provenance-input.vcf"
            header_injection = _write_original_record_info_header(prepared_path, provenance_input, _missing_header_lines(view_stderr))

        normalize_command = [
            bcftools_executable, "norm", "--no-version", "-f", str(reference_fasta), "-c", "e",
            "-m", "-any", "--multi-overlaps", ".",
            *( [] if has_existing_source_mapping else ["--old-rec-tag", ORIGINAL_RECORD_TAG] ),
            "-Oz", "-o", str(normalized_path), str(provenance_input),
        ]
        try:
            completed = _run_bcftools_command(
                normalize_command, persistent_execution=persistent_execution,
                workflow_id=workflow_id, operation="normalize", workspace=work,
                input_paths=[provenance_input, reference_fasta],
                output_paths=[normalized_path], timeout_seconds=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise VCFToolError(f"bcftools reference-aware normalization timed out after {timeout}s.") from exc
        except OSError as exc:
            raise VCFToolError(f"Unable to execute bcftools normalization: {exc}") from exc
        normalized_stderr = (completed.stderr or "").strip()
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "unknown bcftools normalization error").strip()
            raise VCFToolError(f"bcftools reference-aware normalization failed (exit {completed.returncode}): {detail}")
        if not normalized_path.is_file() or normalized_path.stat().st_size == 0:
            raise VCFToolError("bcftools reported success but produced no normalized VCF.")

        drop_command: list[str] = []
        drop_stderr = ""
        if _has_allele_to_drop(input_path):
            sequence_only_path = work / "sequence-alleles.vcf.gz"
            drop_command = [
                bcftools_executable, "view", "--no-version", "-e", 'ALT="*" || ALT~"[][<]"', "-Oz",
                "-o", str(sequence_only_path), str(normalized_path),
            ]
            try:
                drop_result = _run_bcftools_command(
                    drop_command, persistent_execution=persistent_execution,
                    workflow_id=workflow_id, operation="normalize", workspace=work,
                    input_paths=[normalized_path], output_paths=[sequence_only_path], timeout_seconds=timeout,
                )
            except subprocess.TimeoutExpired as exc:
                raise VCFToolError(f"bcftools removal of non-sequence alleles timed out after {timeout}s.") from exc
            except OSError as exc:
                raise VCFToolError(f"Unable to execute bcftools removal of non-sequence alleles: {exc}") from exc
            drop_stderr = (drop_result.stderr or "").strip()
            if drop_result.returncode != 0:
                detail = (drop_result.stderr or drop_result.stdout or "unknown bcftools view error").strip()
                raise VCFToolError(f"bcftools could not remove non-sequence alleles: {detail}")
            if not sequence_only_path.is_file() or sequence_only_path.stat().st_size == 0:
                raise VCFToolError("bcftools reported success but produced no VCF without non-sequence alleles.")
            normalized_path = sequence_only_path

        sort_command = [
            bcftools_executable, "sort", "-Oz", "-o", str(sorted_path),
            str(normalized_path),
        ]
        try:
            sorted_result = _run_bcftools_command(
                sort_command, persistent_execution=persistent_execution,
                workflow_id=workflow_id, operation="sort", workspace=work,
                input_paths=[normalized_path], output_paths=[sorted_path], timeout_seconds=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise VCFToolError(f"bcftools sorting timed out after {timeout}s.") from exc
        except OSError as exc:
            raise VCFToolError(f"Unable to execute bcftools sorting: {exc}") from exc
        sorted_stderr = (sorted_result.stderr or "").strip()
        if sorted_result.returncode != 0:
            detail = (sorted_result.stderr or sorted_result.stdout or "unknown bcftools sort error").strip()
            raise VCFToolError(f"bcftools sorting of normalized VCF failed (exit {sorted_result.returncode}): {detail}")
        if not sorted_path.is_file() or sorted_path.stat().st_size == 0:
            raise VCFToolError("bcftools reported success but produced no sorted VCF.")

        source_only_plain_path = work / "source-only-format-fields.vcf"
        source_only_compressed_path = work / "source-only-format-fields.vcf.gz"
        source_only_format_fields = _strip_vcf45_number_m_format_fields(
            input_path,
            sorted_path,
            source_only_plain_path,
            source_only_format_fields,
        )
        source_only_stderr = ""
        source_only_command: list[str] = []
        if source_only_format_fields:
            source_only_command = [
                bcftools_executable,
                "view",
                "--no-version",
                "-Oz",
                "-o",
                str(source_only_compressed_path),
                str(source_only_plain_path),
            ]
            try:
                source_only_result = _run_bcftools_command(
                    source_only_command, persistent_execution=persistent_execution,
                    workflow_id=workflow_id, operation="convert", workspace=work,
                    input_paths=[source_only_plain_path],
                    output_paths=[source_only_compressed_path], timeout_seconds=timeout,
                )
            except subprocess.TimeoutExpired as exc:
                raise VCFToolError(
                    f"bcftools compression of source-only FORMAT output timed out after {timeout}s."
                ) from exc
            except OSError as exc:
                raise VCFToolError(
                    f"Unable to execute bcftools compression of source-only FORMAT output: {exc}"
                ) from exc
            source_only_stderr = (source_only_result.stderr or "").strip()
            if source_only_result.returncode != 0:
                detail = (
                    source_only_result.stderr
                    or source_only_result.stdout
                    or "unknown bcftools view error"
                ).strip()
                raise VCFToolError(
                    f"bcftools could not compress source-only FORMAT output: {detail}"
                )
            if not source_only_compressed_path.is_file() or source_only_compressed_path.stat().st_size == 0:
                raise VCFToolError(
                    "bcftools reported success but produced no source-only normalized VCF."
                )
            os.replace(source_only_compressed_path, sorted_path)

        reference_identity_after = _reference_artifact_identity(reference_fasta)
        if reference_identity_after != reference_identity_before:
            raise VCFToolError(
                "Reference FASTA or index artifacts changed during normalization; staged outputs will not be published."
            )

        source_child_reconciliation = _validate_source_child_reconciliation(
            input_path, sorted_path
        )

        index_command = [bcftools_executable, "index", "--csi", "--force", str(sorted_path)]
        try:
            indexed_result = _run_bcftools_command(
                index_command, persistent_execution=persistent_execution,
                workflow_id=workflow_id, operation="index", workspace=work,
                input_paths=[sorted_path], output_paths=[staged_index_path], timeout_seconds=120,
            )
        except subprocess.TimeoutExpired as exc:
            raise VCFToolError("bcftools VCF indexing timed out after 120s.") from exc
        except OSError as exc:
            raise VCFToolError(f"Unable to execute bcftools VCF indexing: {exc}") from exc
        indexed_stderr = (indexed_result.stderr or "").strip()
        if indexed_result.returncode != 0:
            detail = (indexed_result.stderr or indexed_result.stdout or "unknown bcftools index error").strip()
            raise VCFToolError(f"bcftools CSI indexing failed (exit {indexed_result.returncode}): {detail}")
        if not staged_index_path.is_file() or staged_index_path.stat().st_size == 0:
            raise VCFToolError("bcftools reported success but produced no VCF index.")

        index_validation = _validate_vcf_index_record_counts(
            sorted_path,
            bcftools_executable=bcftools_executable,
            timeout_seconds=120,
            persistent_execution=persistent_execution,
            workflow_id=workflow_id,
            workspace=work,
        )

        # Flush staged files before publication. The private directory is on the
        # destination filesystem, so os.replace avoids cross-device partial copies.
        for staged in (sorted_path, staged_index_path):
            with staged.open("rb") as handle:
                os.fsync(handle.fileno())

        output_backup = work / "previous.vcf.gz"
        index_backup = work / "previous.vcf.gz.csi"
        moved_old_output = False
        moved_old_index = False
        published_output = False
        published_index = False
        try:
            if output_path.exists():
                os.replace(output_path, output_backup)
                moved_old_output = True
            if index_path.exists():
                os.replace(index_path, index_backup)
                moved_old_index = True

            os.replace(sorted_path, output_path)
            published_output = True
            os.replace(staged_index_path, index_path)
            published_index = True
        except BaseException:
            if published_output:
                output_path.unlink(missing_ok=True)
            if published_index:
                index_path.unlink(missing_ok=True)
            if moved_old_output and output_backup.exists():
                os.replace(output_backup, output_path)
            if moved_old_index and index_backup.exists():
                os.replace(index_backup, index_path)
            raise

        return {
            "tool": "bcftools",
            "tool_version": version_line,
            "tool_execution_record_ids": (
                [str(item) for item in persistent_execution.execution_record_ids]
                if persistent_execution is not None else []
            ),
            "expected_tool_version": expected_bcftools_version,
            "htslib_version": detected_htslib_version,
            "expected_htslib_version": expected_htslib_version,
            "bcftools_profile_id": settings.bcftools_profile_id,
            "operation": "reference_aware_normalization_sort_index",
            "command": " && ".join([
                " ".join(view_command),
                header_injection or "preserve existing SIRALOOM_ORIG mapping",
                " ".join(normalize_command),
                *([" ".join(drop_command)] if drop_command else []),
                " ".join(sort_command),
                " ".join(source_only_command) if source_only_command else "preserve source fields unchanged",
                " ".join(index_command),
            ]),
            "reference_fasta": str(reference_fasta),
            "reference_identity": reference_identity_before,
            "reference_check": "error",
            "multiallelic_mode": MULTIALLELIC_POLICY,
            "multiallelic_overlap_policy": MULTIALLELIC_OVERLAP_POLICY,
            "source_record_mapping_tag": ORIGINAL_RECORD_TAG,
            "source_record_mapping_policy": "BCFTOOLS_OLD_REC_TAG_SOURCE_ALT_INDEX",
            "mnv_policy": MNV_POLICY,
            "compression": "BGZF",
            "index": "CSI",
            "index_path": str(index_path),
            "index_validation": index_validation,
            "source_child_reconciliation": source_child_reconciliation,
            "source_only_format_fields": source_only_format_fields,
            "source_only_format_fields_policy": (
                "IMMUTABLE_SOURCE_VCF_ONLY" if source_only_format_fields else None
            ),
            "gvcf_wildcard_command": "bcftools view -A",
            "stderr": "\n".join(
                x for x in (
                    view_stderr, normalized_stderr, drop_stderr, sorted_stderr,
                    source_only_stderr, indexed_stderr,
                ) if x
            ),
        }


def _has_allele_to_drop(path: Path) -> bool:
    opener = gzip.open if path.name.lower().endswith((".gz", ".bgz")) else open
    with opener(path, "rt", encoding="utf-8-sig") as handle:
        for line in handle:
            if line.startswith("#"):
                continue
            fields = line.split("\t", 5)
            alternates = fields[4] if len(fields) > 5 else ""
            if ("*" in alternates or "<" in alternates or "[" in alternates or "]" in alternates) and any(
                alt not in GVCF_WILDCARD_ALLELES and not is_sequence_allele(alt) for alt in alternates.split(",")
            ):
                return True
    return False


_UNDECLARED = re.compile(r"\b(INFO|FORMAT|FILTER|[Cc]ontig) '([^'\s]+)' .*?is not defined in the header")
_USUAL_FORMAT = {"GT": ("1", "String"), "AD": ("R", "Integer"), "DP": ("1", "Integer"), "GQ": ("1", "Integer"), "PL": ("G", "Integer"),
                 "GL": ("G", "Float"), "PS": ("1", "Integer"), "FT": ("1", "String"), "VAF": ("A", "Float"), "AF": ("A", "Float")}


def _missing_header_lines(complaints: str) -> str:
    """Header lines for the tags that the file uses without declaring them, which the VCF standard allows.

    bcftools 1.25 names each of them once while it reads the file; its next command could not write them
    ("INFO tag id is too large"), and the whole analysis failed.
    """
    lines: dict[tuple[str, str], str] = {}
    for kind, name in _UNDECLARED.findall(complaints):
        if kind == "FILTER":
            line = f'##FILTER=<ID={name},Description="Not described in the delivered file">'
        elif kind in {"Contig", "contig"}:
            line = f"##contig=<ID={name}>"
        else:
            # The names that the standard itself defines keep their meaning (DP is a number, END a place).
            known = _reserved_vcf45_info_definition(name) if kind == "INFO" else _reserved_base_modification_format_definition(name)
            number, value_type = _USUAL_FORMAT.get(name, (".", "String")) if kind == "FORMAT" else (".", "String")
            if known:
                number, value_type = known["Number"], known["Type"]
            line = f'##{kind}=<ID={name},Number={number},Type={value_type},Description="Not described in the delivered file">'
        lines.setdefault((kind.lower(), name), line + "\n")
    return "".join(lines.values())


def _write_original_record_info_header(source: Path, destination: Path, missing_lines: str = "") -> str:
    """Attach immutable source-GT provenance before BCFtools splits ALT alleles.

    BCFtools rewrites GT when a multiallelic record is split. The selected ALT
    remains in GT and non-selected ALTs become missing under the conservative
    overlap policy. These Number=1 FORMAT fields preserve the pre-split GT and
    original ALT count on every emitted child record.
    """
    opener = gzip.open if source.name.lower().endswith((".gz", ".bgz")) else open
    info_header_line = (
        '##INFO=<ID=SIRALOOM_ORIG,Number=.,Type=String,'
        'Description="Original source record CHROM|POS|REF|ALT|USED_ALT_IDX">\n'
    )
    source_gt_header_line = (
        '##FORMAT=<ID=SIRALOOM_SOURCE_GT,Number=1,Type=String,'
        'Description="Sample GT on routed sequence input before SIRALOOM per-ALT splitting">\n'
    )
    source_alt_count_header_line = (
        '##FORMAT=<ID=SIRALOOM_SOURCE_ALT_COUNT,Number=1,Type=Integer,'
        'Description="Number of ALT alleles in routed sequence input before splitting">\n'
    )
    found_chrom_header = False
    with opener(source, "rt", encoding="utf-8-sig") as input_handle, destination.open(
        "w", encoding="utf-8", newline=""
    ) as output_handle:
        for line in input_handle:
            if line.startswith("#CHROM"):
                output_handle.write(missing_lines)
                output_handle.write(info_header_line)
                output_handle.write(source_gt_header_line)
                output_handle.write(source_alt_count_header_line)
                found_chrom_header = True
                output_handle.write(line)
                continue
            if line.startswith("#"):
                output_handle.write(line)
                continue
            fields = line.rstrip("\r\n").split("\t")
            if len(fields) < 8:
                raise VCFToolError("Cannot add source mapping to a malformed prepared VCF record.")

            alternate_count = len(fields[4].split(","))
            if len(fields) > 9:
                format_keys = [] if fields[8] in {"", "."} else fields[8].split(":")
                if SOURCE_GT_FORMAT_TAG in format_keys or SOURCE_ALT_COUNT_FORMAT_TAG in format_keys:
                    raise VCFToolError("Input VCF uses a reserved SIRALOOM source-genotype FORMAT tag.")
                gt_index = format_keys.index("GT") if "GT" in format_keys else None
                updated_samples: list[str] = []
                for sample_value in fields[9:]:
                    values = [] if sample_value in {"", "."} and not format_keys else sample_value.split(":")
                    if len(values) > len(format_keys):
                        raise VCFToolError("Cannot preserve source GT from a malformed sample FORMAT value.")
                    values.extend(["."] * (len(format_keys) - len(values)))
                    source_gt = values[gt_index] if gt_index is not None else "."
                    values.extend([source_gt, str(alternate_count)])
                    updated_samples.append(":".join(values))
                fields[8] = ":".join([
                    *format_keys,
                    SOURCE_GT_FORMAT_TAG,
                    SOURCE_ALT_COUNT_FORMAT_TAG,
                ])
                fields[9:] = updated_samples

            if alternate_count == 1:
                try:
                    position = int(fields[1])
                except ValueError as exc:
                    raise VCFToolError("Cannot add source mapping to a record with invalid POS.") from exc
                if position < 1:
                    raise VCFToolError("Cannot add source mapping to a record with invalid POS.")
                source_value = f"{fields[0]}|{position}|{fields[3]}|{fields[4]}|1"
                fields[7] = (
                    f"{fields[7]};SIRALOOM_ORIG={source_value}"
                    if fields[7] not in {"", "."}
                    else f"SIRALOOM_ORIG={source_value}"
                )
            output_handle.write("\t".join(fields) + "\n")
    if not found_chrom_header:
        destination.unlink(missing_ok=True)
        raise VCFToolError("Cannot declare source mapping: prepared VCF has no #CHROM header.")
    return (
        "inject reserved SIRALOOM_ORIG source mappings and "
        "SIRALOOM_SOURCE_GT/SIRALOOM_SOURCE_ALT_COUNT FORMAT provenance"
    )


def _validate_existing_source_genotype_fields(input_path: Path) -> None:
    """Reject re-normalization when the immutable source genotype lineage is absent."""
    opener = gzip.open if input_path.name.lower().endswith((".gz", ".bgz")) else open
    definitions: dict[str, str] = {}
    header_columns: int | None = None
    with opener(input_path, "rt", encoding="utf-8-sig") as handle:
        for line in handle:
            if line.startswith("##FORMAT=<ID="):
                tag = line.split("##FORMAT=<ID=", 1)[1].split(",", 1)[0]
                if tag in {SOURCE_GT_FORMAT_TAG, SOURCE_ALT_COUNT_FORMAT_TAG}:
                    definitions[tag] = line.rstrip("\r\n")
            elif line.startswith("#CHROM"):
                header_columns = len(line.rstrip("\r\n").split("\t"))
                break
    expected_definitions = {
        SOURCE_GT_FORMAT_TAG: '##FORMAT=<ID=SIRALOOM_SOURCE_GT,Number=1,Type=String,Description="Sample GT on routed sequence input before SIRALOOM per-ALT splitting">',
        SOURCE_ALT_COUNT_FORMAT_TAG: '##FORMAT=<ID=SIRALOOM_SOURCE_ALT_COUNT,Number=1,Type=Integer,Description="Number of ALT alleles in routed sequence input before splitting">',
    }
    if definitions != expected_definitions:
        raise VCFToolError(
            "Existing normalized VCF lacks the complete SIRALOOM source-genotype provenance contract."
        )
    if header_columns is None:
        raise VCFToolError("Existing source-mapping VCF is missing its #CHROM header.")

    sample_count = max(0, header_columns - 9)
    if sample_count == 0:
        return
    with opener(input_path, "rt", encoding="utf-8-sig") as handle:
        for line in handle:
            if not line or line.startswith("#"):
                continue
            fields = line.rstrip("\r\n").split("\t")
            if len(fields) != header_columns or len(fields) < 10:
                raise VCFToolError("Existing source-genotype VCF has a malformed record.")
            format_keys = fields[8].split(":")
            if SOURCE_GT_FORMAT_TAG not in format_keys or SOURCE_ALT_COUNT_FORMAT_TAG not in format_keys:
                raise VCFToolError("Existing normalized record is missing source-genotype FORMAT fields.")
            mapping_values = [
                item.partition("=")[2]
                for item in fields[7].split(";")
                if item.partition("=")[0] == ORIGINAL_RECORD_TAG
            ]
            if len(mapping_values) != 1:
                raise VCFToolError("Existing normalized record has a missing or duplicate source mapping.")
            mapping = mapping_values[0].split("|", 4)
            if len(mapping) != 5:
                raise VCFToolError("Existing normalized record has a malformed source mapping.")
            gt_index = format_keys.index(SOURCE_GT_FORMAT_TAG)
            count_index = format_keys.index(SOURCE_ALT_COUNT_FORMAT_TAG)
            for sample_value in fields[9:]:
                values = sample_value.split(":")
                if max(gt_index, count_index) >= len(values):
                    raise VCFToolError("Existing normalized sample is missing source-genotype FORMAT values.")
                try:
                    alt_count = int(values[count_index])
                except ValueError as exc:
                    raise VCFToolError("Existing normalized sample has an invalid source ALT count.") from exc
                if alt_count < 1:
                    raise VCFToolError("Existing normalized sample has a non-positive source ALT count.")
                if alt_count != len(mapping[3].split(",")):
                    raise VCFToolError("Existing normalized source ALT count disagrees with its source mapping.")

def _reject_original_record_tag_collision(input_path: Path, *, allow_existing: bool) -> bool:
    opener = gzip.open if input_path.name.lower().endswith((".gz", ".bgz")) else open
    has_definition = False
    has_reserved_source_format_definition = False
    header = None
    with opener(input_path, "rt", encoding="utf-8-sig") as handle:
        for line in handle:
            if line.startswith("#CHROM"):
                header = line
                break
            if line.startswith(f"##INFO=<ID={ORIGINAL_RECORD_TAG},"):
                if not allow_existing:
                    raise VCFToolError(
                        f"Input VCF already declares reserved INFO tag {ORIGINAL_RECORD_TAG}."
                    )
                has_definition = line.startswith(
                    '##INFO=<ID=SIRALOOM_ORIG,Number=.,Type=String,Description="Original source record '
                )
                if not has_definition:
                    raise VCFToolError("Existing source-mapping tag does not match the SIRALOOM mapping contract.")
            if line.startswith(f"##FORMAT=<ID={SOURCE_GT_FORMAT_TAG},") or line.startswith(
                f"##FORMAT=<ID={SOURCE_ALT_COUNT_FORMAT_TAG},"
            ):
                has_reserved_source_format_definition = True
                if not allow_existing:
                    raise VCFToolError("Input VCF already declares a reserved SIRALOOM source-genotype FORMAT tag.")
    if not has_definition:
        if has_reserved_source_format_definition:
            raise VCFToolError(
                "SIRALOOM source-genotype FORMAT fields require a matching SIRALOOM_ORIG source mapping."
            )
        return False

    if header is None:
        raise VCFToolError("Input VCF is missing its #CHROM header.")
    columns = len(header.rstrip("\r\n").split("\t"))
    with opener(input_path, "rt", encoding="utf-8-sig") as handle:
        for line in handle:
            if not line or line.startswith("#"):
                continue
            fields = line.rstrip("\r\n").split("\t")
            if len(fields) != columns or len(fields) < 8:
                raise VCFToolError("Existing source-mapping VCF has a malformed record.")
            tags = [
                item.partition("=")[2]
                for item in fields[7].split(";")
                if item.partition("=")[0] == ORIGINAL_RECORD_TAG
            ]
            if len(tags) != 1:
                raise VCFToolError("Existing source-mapping VCF has a missing or malformed mapping.")
            mapping = tags[0].split("|", 4)
            if len(mapping) not in {4, 5}:
                raise VCFToolError("Existing source-mapping VCF has a missing or malformed mapping.")
            try:
                source_position = int(mapping[1])
                source_alt_index = int(mapping[4]) if len(mapping) == 5 else 1
            except ValueError as exc:
                raise VCFToolError("Existing source-mapping VCF has invalid coordinates or ALT index.") from exc
            source_alternates = mapping[3].split(",")
            if (
                source_position < 1
                or (len(mapping) == 4 and len(source_alternates) != 1)
                or source_alt_index < 1
                or source_alt_index > len(source_alternates)
            ):
                raise VCFToolError("Existing source-mapping VCF has invalid coordinates or ALT index.")
    return True

def classify_records(path: str | Path) -> dict:
    import gzip

    p = Path(path)
    opener = gzip.open if p.name.lower().endswith((".gz", ".bgz")) else open
    multiallelic = 0
    symbolic = 0
    gvcf_markers = 0
    records = 0
    with opener(p, "rt", encoding="utf-8-sig") as fh:
        for raw in fh:
            line = raw.rstrip("\n")
            if line.startswith("#"):
                continue
            fields = line.split("\t")
            if len(fields) < 5:
                continue
            records += 1
            alts = fields[4].split(",")
            if len(alts) > 1:
                multiallelic += 1
            if any(
                alt.startswith("<") or alt.startswith("*") or "[" in alt or "]" in alt
                for alt in alts
            ):
                symbolic += 1
            if any(alt in GVCF_WILDCARD_ALLELES for alt in alts):
                gvcf_markers += 1
    return {
        "records": records,
        "multiallelic_records": multiallelic,
        "symbolic_records": symbolic,
        "gvcf_markers": gvcf_markers,
    }
