"""Layer 2: generated files full of awkward-but-legal records keep SIRALOOM's counts exact.

Runs the real chain up to the annotation boundary (contig harmonisation, routing, bcftools
normalization, the normalized-variant iterator and the whole-file tally) on files written by
``scripts/validation/generate_edge_case_vcf.py`` with several seeds and both naming styles, and
compares every count with the generator's independent expectation. Needs the GRCh38 reference
and bcftools; skipped where they are absent (the full analysis is run by the release test).
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = Path(os.environ.get(
    "SIRALOOM_TEST_GRCH38_FASTA",
    "/opt/siraloom/resource-cache/1069900b-4d75-4c4e-bfac-065acdc96dad/SIRALOOM_REFERENCE/"
    "grch38-full-plus-hs38d1/sequences/GRCh38_full_plus_hs38d1.fa",
))

pytestmark = pytest.mark.skipif(
    not REFERENCE.is_file() or shutil.which("bcftools") is None,
    reason="GRCh38 reference FASTA or bcftools not available",
)


@pytest.mark.parametrize("naming", ["ucsc", "ensembl"])
@pytest.mark.parametrize("seed", [17, 23, 101])
def test_generated_edge_cases_reconcile_exactly(tmp_path, naming, seed):
    sys.path.insert(0, str(ROOT / "scripts" / "validation"))
    from generate_edge_case_vcf import generate

    from backend.app.config import settings
    from backend.app.domain.contig_harmonization import harmonize_contig_names
    from backend.app.domain.normalization import iter_normalized_vcf
    from backend.app.domain.reference import FastaReference
    from backend.app.domain.vcf_tools import normalize_vcf_with_bcftools, route_vcf_records
    from backend.app.domain.whole_file_check import WholeFileTally

    sample = "SAMPLE"
    expected = generate(REFERENCE, tmp_path / "edge", sample, naming=naming, seed=seed, filler=2500)
    vcf = tmp_path / "edge.vcf.gz"
    reference = FastaReference(REFERENCE)
    lengths = {name: reference.contig_length(name) for name in reference.contigs}

    plan = harmonize_contig_names(vcf, lengths, "GRCh38", tmp_path / "renamed",
                                  bcftools_executable=shutil.which("bcftools"))
    assert plan.applied == (naming == "ensembl")
    source = plan.output_path or vcf

    routing = route_vcf_records(source, tmp_path / "routing", reference_contig_lengths=lengths)
    assert routing["non_primary_contig_records"] == expected["excluded_contig_records"]  # HLA allele + decoy
    assert routing["mitochondrial_variant_records"] == expected["mitochondrial_routed"]

    normalized = tmp_path / "normalized.vcf.gz"
    if settings.bcftools_version not in os.popen("bcftools --version").read():
        pytest.skip("bcftools build differs from the pinned version")
    normalize_vcf_with_bcftools(routing["sequence_path"], normalized, reference_fasta=REFERENCE)

    tally = WholeFileTally()
    for variant in iter_normalized_vcf(normalized, "GRCh38", sample_name=sample):
        tally.add("GRCh38", variant.chromosome, variant.position, variant.reference, variant.alternate)
    tally.raise_for_unusable()
    result = tally.result()
    assert result["duplicate_records"] == expected["duplicate_records"], json.dumps(result)[:2000]
    assert result["distinct_variants"] == expected["distinct_carried_variants"]
    assert result["long_allele_records"] == expected["long_alleles"]
    assert set(result["contigs"]) <= {"chr1", "chr20", "chrX"}
