"""What ClinVar's words say about a variant (N477)."""
from types import SimpleNamespace
from uuid import uuid4

import pytest

from backend.app.evidence.engine import EvidenceEngine


@pytest.mark.parametrize("words, direction", [
    ("Pathogenic", "SUPPORTS"), ("Likely pathogenic", "SUPPORTS"), ("Pathogenic/Likely pathogenic", "SUPPORTS"), ("Pathogenic; risk factor", "SUPPORTS"),
    ("Conflicting classifications of pathogenicity", "NEUTRAL"), ("Conflicting interpretations of pathogenicity", "NEUTRAL"),
    ("Uncertain significance", "NEUTRAL"), ("Benign", "REFUTES"), ("Likely benign", "REFUTES"), ("Benign/Likely benign", "REFUTES"), (None, "NEUTRAL")])
def test_direction(words, direction):
    record = SimpleNamespace(classification=words, accession="VCV000000001", version="1", record_type="VCV", payload={})
    found = EvidenceEngine().build_from_clinvar_assertions(variant_id=uuid4(), assertions=[record], resource_id=uuid4(), resource_name="ClinVar",
                                                           resource_version="2027-02", request_fingerprint="f", execution_metadata={})
    assert [f.direction for f in found] == [direction]


def test_a_cell_of_the_table_is_never_a_formula():
    """N478: a cell that begins with a minus or a tab can be a formula too; a lone minus and a number stay as they are."""
    import csv
    import io

    from backend.app.reporting.variant_report import render_csv

    texts = {"gene": "-2+3+cmd", "transcript": "\t=1+1", "consequence": "=1", "alternate": "-", "reference": "A", "global_af": -0.5}
    row = next(csv.DictReader(io.StringIO(render_csv([texts]).decode())))
    assert {k: row[k] for k in texts} == {"gene": "'-2+3+cmd", "transcript": "'\t=1+1", "consequence": "'=1", "alternate": "-", "reference": "A", "global_af": "-0.5"}
