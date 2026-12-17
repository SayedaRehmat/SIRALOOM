import os
import shutil

import pytest

from backend.app.domain.vcf_tools import VCFToolError, normalize_vcf_with_bcftools, route_vcf_records
from backend.app.domain.vcf_validation import (
    StrictVCFValidationError,
    validate_vcf_reference_alleles,
    validate_vcf_strict,
)
from tests.conformance.vcf_fuzz import REF_SEQ, generate, reference

CASES = int(os.environ.get("SIRALOOM_FUZZ_CASES", "300"))


@pytest.mark.parametrize("seed", range(CASES))
def test_generated_vcf_is_accepted_with_one_disposition_per_record_or_refused_with_a_code(tmp_path, seed):
    source = generate(tmp_path / f"case{seed}.vcf", seed)
    fasta = reference(tmp_path)
    try:
        validate_vcf_strict(source, reference_contigs={"chr1"})
        validate_vcf_reference_alleles(source, fasta)
    except StrictVCFValidationError as exc:
        assert exc.code, "a refusal must name its error code"
        return
    routing = route_vcf_records(source, tmp_path / "routed", reference_contig_lengths={"chr1": len(REF_SEQ)})
    reconciliation = routing["record_reconciliation"]
    assert reconciliation["balanced"], reconciliation
    assert reconciliation["delta"] == 0
    if routing.get("sequence_path") and shutil.which("bcftools"):
        # The records that reach normalisation must be normalised or refused with a named error, never crash.
        try:
            normalize_vcf_with_bcftools(routing["sequence_path"], tmp_path / "normalized.vcf.gz", reference_fasta=fasta)
        except VCFToolError as exc:
            pytest.fail(f"accepted records were refused at normalisation: {exc}")
