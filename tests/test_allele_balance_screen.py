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


def test_too_few_sites_says_so_instead_of_passing():
    assert allele_balance_screen(_rows(0.0, n=100))["status"] == "INSUFFICIENT_DATA"


def test_rows_without_allele_depths_are_ignored_not_fatal():
    rows = [("0/1", "."), ("1/1", ""), ("0/1", "a,b")] + _rows(0.0)
    assert allele_balance_screen(rows)["status"] == "PASS"
