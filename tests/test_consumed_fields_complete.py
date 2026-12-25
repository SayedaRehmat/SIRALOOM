"""Every patient-VCF FORMAT/INFO field the code reads must be in CONSUMED_FIELDS.

Header defects in fields SIRALOOM does not read are tolerated and disclosed; defects in fields it reads stay
strict. If a new reader of a field were added without listing it, a malformed declaration of that field would be
tolerated while the value is used. This test scans the code for field reads and fails on any unlisted one.
"""
import re
from pathlib import Path

from backend.app.domain.vcf_validation import CONSUMED_FIELDS

ROOT = Path(__file__).resolve().parents[1] / "backend" / "app"
READS = {
    "FORMAT": re.compile(r'call_fields\.get\("([A-Z][A-Z0-9_]*)"'),
    "INFO": re.compile(r'\binfo\.get\("([A-Z][A-Z0-9_]*)"'),
}
SCOPE = ("domain/vcf.py", "domain/normalization.py", "domain/sample_identity_qc.py", "domain/family_genotypes.py",
         "workflows/variant.py")


def test_every_read_vcf_field_is_strictly_validated():
    missing = []
    for rel in SCOPE:
        path = ROOT / rel
        if not path.exists():
            continue
        text = path.read_text()
        for scope, pattern in READS.items():
            for key in pattern.findall(text):
                if (scope, key) not in CONSUMED_FIELDS:
                    missing.append(f"{rel}: {scope}/{key}")
    assert not missing, f"fields read but not in CONSUMED_FIELDS: {missing}"
