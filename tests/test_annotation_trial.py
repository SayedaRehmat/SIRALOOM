"""Rule 3: a quick, stratified annotation trial runs before the full annotation of an analysis."""
from pathlib import Path

from backend.app.adapters.annotation.vep import VEPProviderError
from backend.app.workflows.variant import TRIAL_PER_STRATUM, _annotation_trial


def _vcf(path: Path) -> Path:
    lines = ["##fileformat=VCFv4.2", "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO"]
    for chrom in ("chr1", "chr2"):
        for i in range(60):
            lines.append(f"{chrom}\t{1000 + i * 10}\t.\tA\tG\t50\tPASS\t.")       # SNV
            lines.append(f"{chrom}\t{5000 + i * 10}\t.\tA\tAT\t50\tPASS\t.")      # insertion
            lines.append(f"{chrom}\t{9000 + i * 10}\t.\tAT\tA\t50\tPASS\t.")      # deletion
    path.write_text("\n".join(lines) + "\n")
    return path


class _Provider:
    provider_id = "VEP"

    def __init__(self, fail=False):
        self.fail = fail
        self.calls = []
        self.persistent_execution_service = object()
        self.persistent_execution_required = True

    def annotate(self, batch, options):
        self.calls.append(len(batch))
        assert self.persistent_execution_service is None and self.persistent_execution_required is False
        if self.fail:
            raise VEPProviderError("VEP cache does not match the analysis build")
        return [{"chr": v.chromosome} for v in batch]


def test_trial_samples_every_chromosome_and_variant_class_and_passes(tmp_path):
    provider = _Provider()
    trial = _annotation_trial(provider, _vcf(tmp_path / "n.vcf"), "GRCh38", "hg38", 5000)
    assert trial["status"] == "PASSED"
    assert trial["strata"] == 6                     # 2 chromosomes x SNV/insertion/deletion
    assert trial["sampled"] == 6 * TRIAL_PER_STRATUM
    assert provider.persistent_execution_required is True   # restored after the trial


def test_trial_reports_a_systematic_failure_instead_of_raising(tmp_path):
    trial = _annotation_trial(_Provider(fail=True), _vcf(tmp_path / "n.vcf"), "GRCh38", "hg38", 5000)
    assert trial["status"] == "FAILED"
    assert "cache does not match" in trial["error"]
