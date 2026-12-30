"""What ClinVar, gnomAD and the laboratory's earlier patients say about criteria that a person decides (N314)."""
import gzip
from uuid import uuid4

import pytest

from backend.app.adapters.evidence.clinvar import ClinVarVCVProvider
from backend.app.review.gene_suggestions import GeneFacts, gene_query, suggest_gene
from tests.test_clinvar_adapter import _archive, _resolved

OPEN = {c: "REQUIRES_REVIEW" for c in ("PVS1", "PM1", "PP2", "BP1", "PM2", "BS2", "PS4")}


def _facts(term, **facts):
    return GeneFacts(**{"terms": frozenset({term}), "states": OPEN, "mane_select": True, "lof_established": True, **facts})


def _found(f):
    return {r["criterion"]: r["strength"] for r in suggest_gene(f)}


def _counts(bad=0, good=0, short=0):
    return {"missense_pathogenic": bad, "missense_benign": good, "truncating_pathogenic": short}


def test_pvs1_paths_that_are_not_automatic_start_with_their_lowest_strength():
    assert _found(_facts("splice_donor_variant")) == {"PVS1": "MODERATE"}
    assert _found(_facts("start_lost")) == {"PVS1": "SUPPORTING"}
    assert _found(_facts("stop_gained", nmd_predicted=False)) == {"PVS1": "MODERATE"}
    assert _found(_facts("stop_gained", nmd_predicted=None)) == {}                      # nobody looked: no strength from a guess
    assert _found(_facts("splice_donor_variant", read_together=True)) == {}
    assert _found(_facts("splice_donor_variant", mane_select=False)) == {}
    assert _found(_facts("splice_donor_variant", states={**OPEN, "PVS1": "REJECTED"})) == {}


def test_a_gene_that_is_not_on_the_list_gets_no_strength_only_the_count():
    assert _found(_facts("frameshift_variant", lof_established=False, counts=_counts(short=3))) == {"PVS1": None}
    assert _found(_facts("frameshift_variant", lof_established=False, counts=_counts(short=2))) == {}
    assert _found(_facts("frameshift_variant", lof_established=False)) == {}


@pytest.mark.parametrize("counts, z, found", [
    (_counts(228, 21), 6.8, {"PP2": "SUPPORTING"}), (_counts(228, 21), 0.0, {}), (_counts(228, 21), None, {}), (_counts(9, 0), 6.8, {}), (_counts(56, 9), 6.8, {}),
    (_counts(13, 42, 1500), -1.0, {})])
def test_what_kind_of_variant_causes_disease_in_the_gene(counts, z, found):
    assert _found(_facts("missense_variant", counts=counts, missense_z=z)) == found
    assert _found(_facts("synonymous_variant", counts=counts, missense_z=z)) == {}


def test_neighbors_in_the_protein_count_only_when_they_are_denser_than_in_the_rest_of_the_gene():
    near = lambda bad, good, whole: _found(_facts("missense_variant", near={"pathogenic": bad, "benign": good}, counts=_counts(whole, whole), last_position=1000))  # noqa: E731
    assert near(4, 0, 50) == {"PM1": None}          # 0.25 for each position here, 0.05 in the gene
    assert near(4, 0, 100) == {} == near(9, 1, 50) == near(3, 0, 10)
    assert _found(_facts("missense_variant", near={"pathogenic": 9, "benign": 0})) == {}      # nothing is known about the rest of the gene


def test_missense_constraint_of_known_genes():
    from backend.app.domain.gene_constraint import missense_z
    assert missense_z("MYH7") > 5 and abs(missense_z("PAH")) < 1 and missense_z("NO-SUCH-GENE") is None


def test_population_and_earlier_patients():
    assert _found(_facts("missense_variant", two_copies=3)) == {"BS2": None}
    assert _found(_facts("missense_variant", absent_unproven=True)) == {"PM2": "SUPPORTING"}
    known = dict(other_patients=2, shared=(("Seizure", 2),))
    assert _found(_facts("missense_variant", **known)) == {}                            # rare must be shown first
    assert _found(_facts("missense_variant", **known, states={**OPEN, "PM2": "PROPOSED"})) == {"PS4": None}


def test_only_a_chosen_mane_transcript_is_looked_up():
    chosen = {"transcript_selection": {"status": "SELECTED_MANE_SELECT"}, "mane_select": "NM_015338.6", "effect": "stop_gained"}
    assert gene_query(chosen, None) == {"transcript": "NM_015338", "position": None}
    assert gene_query({**chosen, "effect": "intron_variant"}, None) is None
    assert gene_query({**chosen, "transcript_selection": {"status": "REQUIRES_REVIEW"}}, None) is None


def test_every_sentence_has_its_arabic_text():
    from backend.app.evidence.engine import EvidenceEngine
    from backend.app.reporting.arabic import translate

    cases = [_facts("splice_donor_variant"), _facts("start_lost"), _facts("stop_gained", nmd_predicted=False), _facts("stop_gained", lof_established=False, counts=_counts(short=9)),
             _facts("missense_variant", counts=_counts(228, 21), near={"pathogenic": 9, "benign": 0}, last_position=1935, missense_z=6.8),
             _facts("missense_variant", absent_unproven=True, two_copies=4, chromosome="X"),
             _facts("missense_variant", other_patients=2, shared=(("Seizure", 2), ("Hypotonia", 1)), states={**OPEN, "PM2": "PROPOSED"})]
    sentences = {text for f in cases for r in suggest_gene(f) for text in (r["reason"], *r["check"])}
    for found in ({"gene": _counts(1, 2, 3), "near": None}, {"gene": None, "near": {"pathogenic": 1, "benign": 0}}, {"gene": _counts(1, 2, 3), "near": {"pathogenic": 1, "benign": 0}}):
        sentences.add(EvidenceEngine().build_clinvar_gene_evidence(
            variant_id=uuid4(), transcript="NM_015338", position=5, near=8, found=found, resource_id=uuid4(), resource_name="ClinVar", resource_version="1",
            request_fingerprint="f", execution_metadata={})[0].statement)
    assert len(sentences) >= 24
    assert not [s for s in sentences if translate(s) == s]


def test_clinvar_counts_each_clear_variant_once_and_no_combination(tmp_path):
    def protein(*changes):
        return "<HGVSlist>" + "".join(f'<HGVS><NucleotideExpression sequenceAccession="NM_1" /><ProteinExpression change="{c}" /></HGVS>' for c in changes) + "</HGVSlist>"

    good, clash = "criteria provided, single submitter", "criteria provided, conflicting classifications"
    at = lambda n: ("7", 1000 + n, "A", "C")  # noqa: E731
    rows = [([at(1)], good, "Pathogenic", "p.Arg10Cys"), ([at(2)], good, "Likely pathogenic", "p.Arg14Cys"), ([at(3)], good, "Benign", "p.Arg40Cys"),
            ([at(4)], clash, "Pathogenic", "p.Arg12Cys"), ([at(5)], "no assertion criteria provided", "Pathogenic", "p.Arg13Cys"),
            ([at(6)], good, "Pathogenic", "p.Arg20Ter"), ([at(7)], good, "Pathogenic", "p.Gly21fs"), ([at(8)], good, "Benign", "p.Arg22Ter"),
            ([at(9), at(10)], good, "Pathogenic", "p.Arg15Cys"), ([at(11)], good, "Uncertain significance", "p.Arg16Cys")]
    path = tmp_path / "ClinVarVCVRelease_2026-09.xml.gz"
    with gzip.open(path, "wb") as handle:
        handle.write(('<?xml version="1.0"?><ClinVarVariationRelease>' + "".join(
            _archive(f"VCV{n:09d}", n, places, status, result, protein(change, change)) for n, (places, status, result, change) in enumerate(rows, 1))
            + "</ClinVarVariationRelease>").encode())
    provider = ClinVarVCVProvider.from_execution_contract(resolved=_resolved(path), resource_location=str(path), genome_build="GRCh38",
                                                          index_root=str(tmp_path / "cache"))
    assert provider.query_gene(transcript="NM_1.3", protein_position=10, near=8) == {"gene": _counts(2, 1, 2), "near": {"pathogenic": 1, "benign": 0}, "last_position": 40}
    assert provider.query_gene(transcript="NM_2", protein_position=None, near=8) == {"gene": _counts(), "near": None, "last_position": None}
    import sqlite3
    with sqlite3.connect(provider.index_path) as connection:      # an index that an older version made
        connection.execute("DROP TABLE clinvar_gene_counts")
        connection.execute("DROP TABLE clinvar_clear_missense")
    assert provider.query_gene(transcript="NM_1", protein_position=None, near=8) == {"gene": None, "near": None, "last_position": None}
    assert provider.query_gene(transcript="NM_1", protein_position=10, near=8)["near"] == {"pathogenic": 1, "benign": 0}     # the same answer without the table
