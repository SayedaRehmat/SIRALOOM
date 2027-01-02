"""HGVS of each reported variant agrees with the called variant before a report is generated or signed."""
from backend.app.reporting.hgvs_check import blocking_problems, check_finding


def _f(ref, alt, c=None, p=None, transcript="ENST00000375687.10", effect="missense_variant"):
    return {"genomic": {"reference": ref, "alternate": alt}, "hgvs": {"c": c, "p": p}, "transcript": transcript,
            "consequence": effect, "gene": "ASXL1"}


def test_real_vep_output_passes():
    # VEP 116 output for chr20:32434638 A>G (ASXL1, plus strand)
    f = _f("A", "G", "ENST00000375687.10:c.1926A>G", "ENSP00000364839.4:p.Gly642=", effect="synonymous_variant")
    assert check_finding(f, strand=1)["status"] == "PASS"


def test_minus_strand_alleles_are_complemented():
    f = _f("C", "T", "ENST00000269305.9:c.817C>T", "ENSP00000269305.4:p.Arg273Cys", transcript="ENST00000269305.9")
    assert check_finding(f, strand=-1)["status"] == "FAIL"   # on the minus strand C>T is written G>A
    f["hgvs"]["c"] = "ENST00000269305.9:c.817G>A"
    assert check_finding(f, strand=-1)["status"] == "PASS"


def test_missing_hgvs_on_coding_variant_blocks():
    check = check_finding(_f("A", "G"), strand=1)
    assert check["status"] == "FAIL" and "No c. description" in check["problems"][0]


def test_intergenic_without_hgvs_is_only_a_note():
    assert check_finding(_f("A", "G", effect="intergenic_variant"), strand=None)["status"] == "WARN"


def test_unversioned_transcript_and_wrong_protein_are_reported():
    check = check_finding(_f("A", "G", "ENST00000375687:c.1926A>G", "ENSP00000364839.4:p.Gly642="), strand=1)
    assert any("version" in p for p in check["problems"])
    assert any("must change the amino acid" in p for p in check["problems"])


def test_transcript_mismatch_is_reported():
    check = check_finding(_f("A", "G", "ENST00000999999.1:c.1A>G", "p.Met1?", effect="start_lost"), strand=1)
    assert any("report names transcript" in p for p in check["problems"])


def test_blocking_problems_lists_failing_findings_only():
    ok = {**_f("A", "G"), "hgvs_check": {"status": "PASS", "problems": []}}
    bad = {**_f("A", "G"), "hgvs_check": {"status": "FAIL", "problems": ["No c. description"]}}
    assert blocking_problems([ok, bad]) == ["ASXL1: No c. description"]


def test_vep_without_its_own_fasta_uses_the_pinned_reference_package(tmp_path):
    from types import SimpleNamespace
    from uuid import uuid4

    from backend.app.workflows.variant import _bind_reference_fasta_for_hgvs

    fasta = tmp_path / "ref.fa"
    fasta.write_text(">chr1\nACGT\n")
    (tmp_path / "ref.fa.fai").write_text("chr1\t4\t6\t4\t5\n")
    ref_id = uuid4()
    resource = SimpleNamespace(metadata_json={"fasta_path": str(fasta), "fasta_sha256": "ab" * 32})
    db = SimpleNamespace(get=lambda _model, key: resource if key == ref_id else None)
    analysis = SimpleNamespace(configuration={"resource_plan": {"selected": [
        {"capability": "REFERENCE_PACKAGE", "resource_id": str(ref_id)}]}})
    provider = SimpleNamespace(provider_id="VEP", fasta="", fasta_sha256=None)
    _bind_reference_fasta_for_hgvs(db, analysis, provider)
    assert provider.fasta == str(fasta) and provider.fasta_sha256 == "ab" * 32
    own = SimpleNamespace(provider_id="VEP", fasta="/own.fa", fasta_sha256=None)
    _bind_reference_fasta_for_hgvs(db, analysis, own)
    assert own.fasta == "/own.fa"


def test_a_gene_without_a_protein_is_described_with_n():
    """RNU4-2 (ReNU syndrome) and other RNA genes: VEP writes n., as HGVS asks. Their reports could not be made."""
    def rna(ref, alt, n):
        return {**_f(ref, alt, f"ENST00000363046.1:{n}", transcript="ENST00000363046.1", effect="non_coding_transcript_exon_variant"), "gene": "RNU4-2"}

    assert check_finding(rna("T", "TA", "n.64_65insT"), strand=-1)["status"] == "PASS"
    assert check_finding(rna("T", "C", "n.70A>G"), strand=-1)["status"] == "PASS"
    assert check_finding(rna("T", "C", "n.70A>C"), strand=-1)["status"] == "FAIL"      # a wrong base is still found
    assert check_finding(rna("T", "C", "n.70A>G") | {"hgvs": {"c": "ENST00000363046:n.70A>G"}}, strand=-1)["status"] == "FAIL"
