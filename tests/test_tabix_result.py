"""A source that could not be read is not a source without the variant (N429)."""
import shutil
import subprocess

import pytest

from backend.app.adapters.tabix_result import why_it_failed


def test_only_a_real_look_counts_as_not_listed():
    assert why_it_failed(0, "") is None and why_it_failed(0, None) is None
    assert why_it_failed(1, "Could not open x.vcf.gz: No such file or directory").startswith("Could not open")
    assert why_it_failed(0, "[W::bgzf_read_block] EOF marker is absent. The input may be truncated")


@pytest.mark.skipif(not (shutil.which("tabix") and shutil.which("bgzip")), reason="needs htslib")
def test_gnomad_without_its_file_or_index_stops_instead_of_saying_absent(tmp_path):
    from backend.app.adapters.population.gnomad import GnomADProviderError, LocalGnomADTabixProvider
    from backend.app.domain.schemas import CanonicalVariant

    variant = CanonicalVariant(genome_build="GRCh38", chromosome="chr1", position=10, reference="A", alternate="C", normalization_status="NORMALIZED")
    plain = tmp_path / "g.vcf"
    plain.write_text("##fileformat=VCFv4.2\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\nchr1\t5\t.\tA\tC\t.\tPASS\tAC=1;AN=2;AF=0.5\n")
    subprocess.run(["bgzip", str(plain)], check=True)
    with pytest.raises(GnomADProviderError):
        LocalGnomADTabixProvider(f"{plain}.gz").query_variants([variant])
    with pytest.raises(GnomADProviderError):
        LocalGnomADTabixProvider(str(tmp_path / "gone.vcf.gz")).query_variant(variant)
    subprocess.run(["tabix", "-p", "vcf", f"{plain}.gz"], check=True)
    assert LocalGnomADTabixProvider(f"{plain}.gz").query_variants([variant])[0][0].availability == "NOT_FOUND"
