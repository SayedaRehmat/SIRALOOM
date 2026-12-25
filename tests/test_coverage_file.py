"""Per-gene coverage from mosdepth --thresholds output."""
import gzip

import pytest

from backend.app.quality_coverage import CoverageFileError, parse_mosdepth_thresholds

FILE = (
    "#chrom\tstart\tend\tregion\t1X\t10X\t20X\t30X\n"
    "chr17\t43044294\t43044394\tBRCA1_exon24\t100\t100\t100\t90\n"
    "chr17\t43045677\t43045777\tBRCA1_exon23\t100\t100\t80\t40\n"
    "chr13\t32315507\t32315607\tBRCA2|exon1\t100\t90\t50\t10\n"
)


def test_per_gene_percent_at_the_laboratory_minimum_depth():
    rows = {r["gene"]: r for r in parse_mosdepth_thresholds(gzip.compress(FILE.encode()), min_depth=20)}
    assert rows["BRCA1"]["pct_bases_at_min_depth"] == 90.0 and rows["BRCA1"]["bases"] == 200
    assert rows["BRCA2"]["pct_bases_at_min_depth"] == 50.0


def test_missing_depth_column_names_the_fix():
    with pytest.raises(CoverageFileError, match="no 50X column"):
        parse_mosdepth_thresholds(FILE.encode(), min_depth=50)


def test_not_a_mosdepth_file():
    with pytest.raises(CoverageFileError, match="Not a mosdepth"):
        parse_mosdepth_thresholds(b"gene\tpct\nBRCA1\t99\n", min_depth=20)


def test_inconsistent_counts_are_rejected():
    bad = FILE.replace("\t100\t100\t100\t90\n", "\t100\t100\t500\t90\n", 1)
    with pytest.raises(CoverageFileError, match="inconsistent"):
        parse_mosdepth_thresholds(bad.encode(), min_depth=20)
