"""The real layout of ClinGen's download and service (N432): one record of each, shortened, as of 2027-01-01."""
import io
import json
from types import SimpleNamespace

import pytest

from backend.app.adapters.clingen import variant_pathogenicity as vp

HEADER = ("#Variation\tClinVar Variation Id\tAllele Registry Id\tHGVS Expressions\tHGNC Gene Symbol\tDisease\tMondo Id\tMode of Inheritance\t"
          "Assertion\tApplied Evidence Codes (Met)\tApplied Evidence Codes (Not Met)\tSummary of interpretation\tPubMed Articles\tExpert Panel\t"
          "Guideline\tApproval Date\tPublished Date\tRetracted\tEvidence Repo Link\tUuid\n")


def _row(retracted="false", uuid="u1", names="NM_000277.2:c.1A>G, NC_000012.12:g.102917130T>C, NM_000277.3:c.1A>G", text='says "rare'):
    return (f"NM_000277.2(PAH):c.1A>G (p.Met1Val)\t586\tCA114360\t{names}\tPAH\tphenylketonuria\tMONDO:0009861\tAutosomal recessive inheritance\t"
            f"Pathogenic\tPM3, PP4_Moderate, PVS1_Very Strong\tPS1\t{text}, a, b, c, d, e, f, g\t2574002, 9450897\tPhenylketonuria VCEP\t\t2019-03-23\t"
            f"2019-05-10\t{retracted}\thttps://erepo.genome.network/x\t{uuid}\n")


@pytest.fixture
def file(tmp_path):
    path = tmp_path / "erepo.tsv"
    path.write_text(HEADER + _row() + _row("true", "old") + _row(uuid="long", names="NM_000277.3:c.806delT, " + "x" * 140_000), encoding="utf-8")
    return vp.ClinGenVariantPathogenicityProvider(resource_path=str(path))


def test_the_official_download_is_read(file):
    [found] = file.query_variant(gene="PAH", hgvs=["NM_000277.3:c.1A>G"])
    assert (found.classification, found.expert_panel, found.source_record_id) == ("Pathogenic", "Phenylketonuria VCEP", "ERepo:u1")
    assert [(c.code, c.status, c.strength) for c in found.criterion_assertions] == [
        ("PM3", "MET", "Moderate"), ("PP4", "MET", "Moderate"), ("PVS1", "MET", "Very Strong"), ("PS1", "NOT_MET", None)]


def test_older_names_of_a_deletion_are_the_same_change(file):
    assert [a.source_record_id for a in file.query_variant(gene="PAH", hgvs=["NM_000277.3:c.806del"])] == ["ERepo:long"]


def test_the_same_protein_change_is_not_the_same_variant(file):
    assert file.query_variant(gene="PAH", hgvs=["NP_000268.1:p.Met1Val", "NM_000277.3:c.1A>T"]) == []


def test_names_of_a_variant():
    variant = SimpleNamespace(reference="T", alternate="C", position=102917130, chromosome="chr12", genome_build="GRCh38")
    names = vp.names_of(variant, {"hgvs": {"c": "ENST00000553106.6:c.1A>G", "c_mane_refseq": "NM_000277.3:c.1A>G", "p": "ENSP1:p.Met1?"},
                                  "hgvs_consequences": [{"hgvsc": "ENST1.1:c.1A>G"}, {"hgvsc": None}]})
    assert {"NM_000277.3:c.1A>G", "NC_000012.12:g.102917130T>C", "ENST1.1:c.1A>G"} <= set(names) and not any(":p." in n for n in names)


def test_the_service_is_read_page_by_page(monkeypatch):
    record = {"uuid": "u1", "gene": "PAH", "classification": "Pathogenic", "hgvs": ["NM_000277.3:c.1A>G"], "metCodes": ["PP4_Moderate"],
              "unMetCodes": ["PVS1"], "ep": "Phenylketonuria VCEP", "retracted": False}
    other = {**record, "uuid": "u0", "hgvs": ["NM_000277.3:c.9A>G"]}
    asked = []

    def answer(request, timeout):
        asked.append(request.full_url)
        return io.BytesIO(json.dumps({"data": [other] * vp.PAGE if len(asked) == 1 else [record]}).encode())

    monkeypatch.setattr(vp, "urlopen", answer)
    provider = vp.ClinGenVariantPathogenicityProvider(api_base_url="https://erepo.genome.network")
    assert [a.source_record_id for a in provider.query_variant(gene="PAH", hgvs=["NM_000277.3:c.1A>G"])] == ["ERepo:u1"]
    provider.query_variant(gene="PAH", hgvs=["NM_000277.3:c.2T>G"])
    assert len(asked) == 2      # the second variant of the gene asks nothing again


def test_an_unexpected_answer_is_a_failure_not_an_empty_result(monkeypatch):
    monkeypatch.setattr(vp, "urlopen", lambda *_a, **_k: io.BytesIO(b"<html>"))
    with pytest.raises(vp.ClinGenVariantPathogenicityError):
        vp.ClinGenVariantPathogenicityProvider(api_base_url="https://x").query_variant(gene="PAH")
