"""The record sieve: one unreadable record never costs the patient the whole analysis.

Every kind of single-record fault found by probing (32 kinds) is either read normally or set aside
with its named reason while the rest of the file is analysed; many faults, or a file with nothing
readable, are still refused; out-of-order files are sorted; nothing raises an unnamed error.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from backend.app.domain.record_sieve import sieve_vcf
from backend.app.domain.vcf_tools import route_vcf_records
from backend.app.domain.vcf_validation import (
    StrictVCFValidationError,
    validate_vcf_reference_alleles,
    validate_vcf_strict,
)
from tests.conformance.vcf_fuzz import REF_SEQ, reference

HEADER = [
    "##fileformat=VCFv4.2", f"##contig=<ID=chr1,length={len(REF_SEQ)}>",
    '##INFO=<ID=DP,Number=1,Type=Integer,Description="Depth">',
    '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">',
    '##FORMAT=<ID=AD,Number=R,Type=Integer,Description="Allelic depths">',
    '##FORMAT=<ID=DP,Number=1,Type=Integer,Description="Depth">',
    "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tS",
]
P = 150
R = REF_SEQ[P - 1]
A = "G" if R != "G" else "C"
WRONG = "T" if R != "T" else "A"
GOOD = ["50", "PASS", "DP=20", "GT:AD:DP", "0/1:10,10:20"]


def _clean(pos):
    ref = REF_SEQ[pos - 1]
    return ["chr1", str(pos), ".", ref, "G" if ref != "G" else "C", *GOOD]


SET_ASIDE = {
    "ref_iupac": (["chr1", str(P), ".", "R", A, *GOOD], "VCF_REF_INVALID"),
    "ref_mismatch": (["chr1", str(P), ".", WRONG, A if A != WRONG else "C", *GOOD], "VCF_REFERENCE_MISMATCH"),
    "alt_iupac": (["chr1", str(P), ".", R, "Y", *GOOD], "VCF_ALT_INVALID"),
    "qual_text": (["chr1", str(P), ".", R, A, "abc", *GOOD[1:]], "VCF_QUAL_INVALID"),
    "info_bad_type": (["chr1", str(P), ".", R, A, "50", "PASS", "DP=abc", *GOOD[3:]], "VCF_FIELD_TYPE_INVALID"),
    "filter_empty": (["chr1", str(P), ".", R, A, "50", "", *GOOD[2:]], "VCF_FILTER_INVALID"),
    "gt_garbage": (["chr1", str(P), ".", R, A, *GOOD[:3], "GT:AD:DP", "a/b:10,10:20"], "VCF_GENOTYPE_INVALID"),
    "gt_out_of_range": (["chr1", str(P), ".", R, A, *GOOD[:3], "GT:AD:DP", "0/2:10,10:20"], "VCF_GENOTYPE_INVALID"),
    "ad_count": (["chr1", str(P), ".", R, A, *GOOD[:3], "GT:AD:DP", "0/1:10:20"], "VCF_FIELD_CARDINALITY_INVALID"),
    "ad_text": (["chr1", str(P), ".", R, A, *GOOD[:3], "GT:AD:DP", "0/1:x,y:20"], "VCF_FIELD_TYPE_INVALID"),
    "too_few_columns": (["chr1", str(P), ".", R, A, "50", "PASS"], "VCF_RECORD_INVALID"),
    "extra_column": (["chr1", str(P), ".", R, A, *GOOD, "extra"], "VCF_RECORD_INVALID"),
    "pos_text": (["chr1", "x", ".", R, A, *GOOD], "VCF_POS_INVALID"),
    "pos_beyond_contig": (["chr1", str(len(REF_SEQ) + 50), ".", "A", "G", *GOOD], "VCF_REFERENCE_COORDINATE_INVALID"),
    "id_space": (["chr1", str(P), "rs 1", R, A, *GOOD], "VCF_ID_INVALID"),
    "symbolic_without_end": (["chr1", str(P), ".", R, "<DEL>", *GOOD], "VCF_SV_SPAN_MISSING"),
    "breakend_without_svtype": (["chr1", str(P), ".", R, f"{R}]chr1:20]", *GOOD], "VCF_BREAKEND_SVTYPE_INVALID"),
    "empty_alt": (["chr1", str(P), ".", R, "", *GOOD], "VCF_ALT_INVALID"),
}


def _write(path: Path, rows, raw: bytes | None = None) -> Path:
    data = ("\n".join(HEADER + ["\t".join(row) for row in rows]) + "\n").encode()
    path.write_bytes(raw(data) if callable(raw) else data)
    return path


def _rows_with(anomaly=None):
    rows = [_clean(pos) for pos in range(10, 290, 5) if pos != P]
    if anomaly is not None:
        rows.append(anomaly)
        rows.sort(key=lambda row: int(row[1]) if row[1].isdigit() else 0)
    return rows


def _analyse(tmp_path, path):
    fasta = reference(tmp_path)
    result = sieve_vcf(path, tmp_path / "sieve", reference_contigs={"chr1"}, reference_fasta=fasta)
    validate_vcf_strict(result["path"], reference_contigs={"chr1"})
    validate_vcf_reference_alleles(result["path"], fasta)
    routing = route_vcf_records(result["path"], tmp_path / "routed", reference_contig_lengths={"chr1": len(REF_SEQ)})
    assert routing["record_reconciliation"]["balanced"]
    return result, routing


@pytest.mark.parametrize("name", sorted(SET_ASIDE))
def test_one_unreadable_record_is_set_aside_and_the_rest_analysed(tmp_path, name):
    record, code = SET_ASIDE[name]
    path = _write(tmp_path / "in.vcf", _rows_with(record))
    result, routing = _analyse(tmp_path, path)
    assert result["set_aside_count"] == 1
    entry = result["set_aside"][0]
    assert entry["code"] == code
    assert entry["reason"]
    assert entry["record"].startswith("chr1\t")
    assert routing["sequence_records"] == 55  # every other record analysed


def test_bytes_that_are_not_utf8_in_one_record(tmp_path):
    path = _write(tmp_path / "in.vcf", _rows_with(), raw=lambda d: d.replace(b"DP=20", b"DP=20;NOTE=caf\xe9", 1))
    result, _ = _analyse(tmp_path, path)
    assert [item["code"] for item in result["set_aside"]] == ["VCF_ENCODING_INVALID"]


def test_out_of_order_file_is_sorted_not_refused(tmp_path):
    rows = _rows_with()
    rows = rows[:30] + [rows[40]] + rows[30:40] + rows[41:]
    result, routing = _analyse(tmp_path, _write(tmp_path / "in.vcf", rows))
    assert result["sorted"] and result["set_aside_count"] == 0
    assert routing["sequence_records"] == 55


def test_delivered_record_index_points_at_the_delivered_record(tmp_path):
    rows = _rows_with()
    rows[3][5] = "abc"   # 4th record
    rows[10][6] = ""     # 11th record
    result, _ = _analyse(tmp_path, _write(tmp_path / "in.vcf", rows))
    assert sorted(item["delivered_record_index"] for item in result["set_aside"]) == [4, 11]


def test_many_unreadable_records_refuse_the_file_with_examples(tmp_path):
    rows = _rows_with()
    for row in rows[:6]:
        row[5] = "abc"
    with pytest.raises(StrictVCFValidationError) as exc:
        _analyse(tmp_path, _write(tmp_path / "in.vcf", rows))
    assert exc.value.code == "VCF_TOO_MANY_UNREADABLE_RECORDS"
    assert "VCF_QUAL_INVALID" in str(exc.value) and "line" in str(exc.value)


def test_wrong_build_is_refused_not_sieved(tmp_path):
    rows = [["chr1", str(pos), ".", "T" if REF_SEQ[pos - 1] != "T" else "A", "C", *GOOD] for pos in range(10, 290, 5)]
    rows = [row for row in rows if row[3] != row[4]]
    with pytest.raises(StrictVCFValidationError) as exc:
        _analyse(tmp_path, _write(tmp_path / "in.vcf", rows))
    assert exc.value.code == "VCF_REFERENCE_MISMATCH"  # every record disagrees: nothing is set aside
    # Most (not all) records disagreeing: refused by the bound.
    rows[0] = _clean(10)
    with pytest.raises(StrictVCFValidationError) as exc:
        _analyse(tmp_path, _write(tmp_path / "in2.vcf", rows))
    assert exc.value.code == "VCF_TOO_MANY_UNREADABLE_RECORDS"


def test_file_with_nothing_readable_is_refused_with_the_record_reason(tmp_path):
    record, code = SET_ASIDE["qual_text"]
    with pytest.raises(StrictVCFValidationError) as exc:
        _analyse(tmp_path, _write(tmp_path / "in.vcf", [record]))
    assert exc.value.code == code


def test_header_problems_still_refuse_the_file(tmp_path):
    path = tmp_path / "in.vcf"
    path.write_text("##fileformat=VCFv4.2\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\n", encoding="utf-8")
    with pytest.raises(StrictVCFValidationError) as exc:
        sieve_vcf(path, tmp_path / "sieve")
    assert exc.value.code == "VCF_HEADER_INVALID"


def test_clean_file_is_returned_unchanged(tmp_path):
    path = _write(tmp_path / "in.vcf", _rows_with())
    result = sieve_vcf(path, tmp_path / "sieve")
    assert result["path"] == path and not result["applied"]
