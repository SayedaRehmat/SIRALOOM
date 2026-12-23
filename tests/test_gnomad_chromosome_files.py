"""gnomAD as its publisher gives it: one file for each chromosome."""
import shutil
import subprocess

import pytest

from backend.app.adapters.population.gnomad import LocalGnomADTabixProvider
from backend.app.domain import data_sources as ds
from backend.app.domain.schemas import CanonicalVariant

pytestmark = pytest.mark.skipif(not (shutil.which("tabix") and shutil.which("bgzip")), reason="htslib not installed")
HEAD = "##fileformat=VCFv4.2\n##source=gnomAD v4.1\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"


def _file(folder, chromosome, count):
    path = folder / f"gnomad.exomes.v4.1.sites.{chromosome}.vcf"
    path.write_text(HEAD + f"{chromosome}\t100\t.\tA\tG\t.\tPASS\tAC={count};AN=1000;AF={count / 1000};nhomalt=0\n")
    subprocess.run(["bgzip", "-f", str(path)], check=True)
    subprocess.run(["tabix", "-p", "vcf", f"{path}.gz"], check=True)
    return path.with_name(path.name + ".gz")


def test_the_files_of_one_set_are_one_choice_and_every_chromosome_is_read(tmp_path):
    for chromosome, count in (("chr2", 2), ("chr10", 10), ("chrX", 5)):
        _file(tmp_path, chromosome, count)
    source, listing = ds.BY_KEY["gnomad"], ds.scan([tmp_path])
    offered = ds.find_files(source, listing)
    assert [(i["file"], i["problem"]) for i in offered] == [("gnomad.exomes.v4.1.sites (3 chromosomes)", None)]
    tools = ds.build(source, tmp_path / "gnomad.exomes.v4.1.sites.chr2.vcf.gz", cache=tmp_path / "c", listing=listing)["metadata"]["execution"]["toolchain"]
    assert list(tools["chromosome_files"]) == ["chr2", "chr10", "chrX"] and len(set(tools["chromosome_files_sha256"].values())) == 3
    provider = LocalGnomADTabixProvider(tools["chromosome_files"]["chr2"], chromosome_files=tools["chromosome_files"])
    variants = [CanonicalVariant(genome_build="GRCh38", chromosome=c, position=100, reference="A", alternate="G") for c in ("chrX", "chr2", "chr10", "chr3")]
    counts = [next(o.allele_count for o in found if o.population_code == "GLOBAL") for found in provider.query_variants(variants)]
    assert counts == [5, 2, 10, None]
    assert [next(o.allele_count for o in provider.query_variant(v) if o.population_code == "GLOBAL") for v in variants] == counts


def test_a_set_with_a_missing_index_cannot_be_chosen(tmp_path):
    _file(tmp_path, "chr2", 2)
    broken = _file(tmp_path, "chr3", 3)
    broken.with_name(broken.name + ".tbi").unlink()
    assert ds.find_files(ds.BY_KEY["gnomad"], ds.scan([tmp_path]))[0]["problem"] == "INDEX_MISSING"
