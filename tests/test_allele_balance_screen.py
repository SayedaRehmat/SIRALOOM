"""Hazard A8: contamination / mixed-sample screen from allele balance."""
import random
import shutil
from pathlib import Path

import pytest

from backend.app.domain.sample_identity_qc import allele_balance_screen


def _rows(contamination: float, n: int = 4000, seed: int = 1):
    """Simulated PASS SNVs at depth 40 for a sample mixed with an unrelated one in the given proportion."""
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        own = 0.5 if i % 2 else 1.0                            # half heterozygous, half homozygous-alt
        other = rng.choice([0.0, 0.0, 0.5, 1.0])               # contaminant genotype at the same site
        p = (1 - contamination) * own + contamination * other
        alt = sum(rng.random() < p for _ in range(40))
        rows.append(("0/1" if own == 0.5 else "1/1", f"{40 - alt},{alt}"))
    return rows


def test_clean_sample_passes():
    assert allele_balance_screen(_rows(0.0))["status"] == "PASS"


@pytest.mark.parametrize("contamination", [0.15, 0.25])
def test_mixed_sample_is_flagged(contamination):
    result = allele_balance_screen(_rows(contamination))
    assert result["status"] == "WARN"
    assert "contaminated or mixed" in result["message"]


def test_a_clean_dragen_genome_is_not_warned_about():
    """Failure W2: the first limits came from one DeepVariant genome and warned about 257 of 297 clean DRAGEN genomes
    (`docs/validation/SNV_FAMILIES_2026-12-28.md`). The worst of those 297 was 10.18% heterozygous outside 0.3-0.7 and
    9.13% homozygous-alternate below 0.9. A clean sample at those rates must pass."""
    from backend.app.domain.sample_identity_qc import AB_HET_OUTLIER_LIMIT, AB_HOM_ALT_LOW_LIMIT

    assert AB_HET_OUTLIER_LIMIT > 0.1018 and AB_HOM_ALT_LOW_LIMIT > 0.0913
    rows = ([("0/1", "20,20")] * 898 + [("0/1", "36,4")] * 102          # 10.2% of the heterozygous calls are outside
            + [("1/1", "0,40")] * 909 + [("1/1", "5,35")] * 91)        # 9.1% of the homozygous-alternate calls are low
    assert allele_balance_screen(rows)["status"] == "PASS"


def test_the_laboratory_can_set_its_own_limits():
    """The default is not a validation. A laboratory that measured its own caller passes its own limits."""
    rows = ([("0/1", "20,20")] * 920 + [("0/1", "36,4")] * 80 + [("1/1", "0,40")] * 1000)
    assert allele_balance_screen(rows)["status"] == "PASS"
    strict = allele_balance_screen(rows, het_limit=0.05)
    assert strict["status"] == "WARN" and strict["limits"]["set_by"] == "the laboratory"
    assert "default of the program" in allele_balance_screen(rows)["limits"]["set_by"]


def test_too_few_sites_says_so_instead_of_passing():
    assert allele_balance_screen(_rows(0.0, n=100))["status"] == "INSUFFICIENT_DATA"


def test_rows_without_allele_depths_are_ignored_not_fatal():
    rows = [("0/1", "."), ("1/1", ""), ("0/1", "a,b")] + _rows(0.0)
    assert allele_balance_screen(rows)["status"] == "PASS"


def test_the_result_names_the_standard_behind_the_default_limits():
    """ACMG 2021 (PMID 33927380) puts the limit of detection on the laboratory; the result must say so."""
    answer = allele_balance_screen(_rows(0.0))
    assert answer["limits"]["set_by"].startswith("the default of the program")
    assert "33927380" in answer["limits"]["standard"]
