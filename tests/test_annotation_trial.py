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


def test_trial_reads_only_the_chosen_lines_in_full(tmp_path, monkeypatch):
    """A whole genome was parsed completely (8 minutes) to choose 1,440 records."""
    import gzip

    from backend.app.workflows import variant as workflow

    source = _vcf(tmp_path / "n.vcf").read_text().splitlines()
    source += [f"chr3\t{100 + i}\t.\tA\tC\t50\tPASS\t." for i in range(5000)]
    path = tmp_path / "n.vcf.gz"
    path.write_bytes(gzip.compress(("\n".join(source) + "\n").encode()))
    parsed = []
    original = workflow._iter_variant_batches

    def counted(*args, **kwargs):
        for start, batch in original(*args, **kwargs):
            parsed.append(len(batch))
            yield start, batch

    monkeypatch.setattr(workflow, "_iter_variant_batches", counted)
    trial = _annotation_trial(_Provider(), path, "GRCh38", "hg38", 5000)
    assert trial["sampled"] == 7 * TRIAL_PER_STRATUM and sum(parsed) < 700


def test_a_failed_trial_names_the_chromosome_the_data_do_not_contain(tmp_path):
    class WithoutChr2(_Provider):
        def annotate(self, batch, options):
            if any(v.chromosome == "chr2" for v in batch):
                raise VEPProviderError("VEP exited with 2")
            return super().annotate(batch, options)

    trial = _annotation_trial(WithoutChr2(), _vcf(tmp_path / "n.vcf"), "GRCh38", "hg38", 5000)
    assert trial["status"] == "FAILED" and trial["error"].startswith("only chromosome chr2 fails")
