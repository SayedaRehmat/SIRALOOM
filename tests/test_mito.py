"""Mitochondrial variants: sequence and genes, the level in the file, the criteria of 2020, and what is proposed."""
from collections import Counter

import pytest

from backend.app.mito import criteria, genome
from backend.app.mito.calls import MitochondrialFileError, read_calls
from backend.app.mito.evaluate import evaluate
from backend.app.mito.knowledge import Knowledge, disease_class, neighbors
from backend.app.mito.sources import MitoFrequencies
from tests.mito_data import HEAD, ClinVar, gnomad, record


def _one(position, reference, alternate):
    return genome.hgvs(position, reference, alternate).split(":")[1], [(e.gene.symbol, e.term, e.protein) for e in genome.effects(position, reference, alternate)]


@pytest.mark.parametrize("variant, name, effects", [
    # Names as MITOMAP, ClinVar and gnomAD give them.
    ((3243, "A", "G"), "m.3243A>G", [("MT-TL1", "non_coding_transcript_exon_variant", None)]),
    ((11778, "G", "A"), "m.11778G>A", [("MT-ND4", "missense_variant", "p.(Arg340His)")]),
    ((8993, "T", "G"), "m.8993T>G", [("MT-ATP6", "missense_variant", "p.(Leu156Arg)")]),
    ((14484, "T", "C"), "m.14484T>C", [("MT-ND6", "missense_variant", "p.(Met64Val)")]),          # on the other strand
    ((1555, "A", "G"), "m.1555A>G", [("MT-RNR1", "non_coding_transcript_exon_variant", None)]),
    ((7445, "A", "G"), "m.7445A>G", [("MT-CO1", "stop_retained_variant", "p.(Ter514=)")]),
    ((8344, "A", "G"), "m.8344A>G", [("MT-TK", "non_coding_transcript_exon_variant", None)]),
    ((263, "A", "G"), "m.263A>G", []),
    ((4472, "T", "C"), "m.4472T>C", [("MT-ND2", "start_retained_variant", "p.(Met1=)")]),
])
def test_known_variants_have_their_known_names(variant, name, effects):
    assert _one(*variant) == (name, effects)


def test_a_change_in_two_overlapping_genes_names_both_the_worse_first():
    found = genome.effects(8529, "G", "A")
    assert [(e.gene.symbol, e.term) for e in found] == [("MT-ATP8", "stop_gained"), ("MT-ATP6", "start_retained_variant")]


def test_repeats_are_written_alike_wherever_the_caller_puts_them():
    assert genome.normalized(8280, "ACCCCCTCTA", "A") == genome.normalized(8270, "CACCCCCTCT", "C")
    assert genome.hgvs(*genome.normalized(8270, "CACCCCCTCT", "C")) == "NC_012920.1:m.8281_8289del"
    assert genome.hgvs(*genome.normalized(309, "C", "CC")).endswith("m.309dup")
    assert genome.matches_reference(3107, "C") and not genome.matches_reference(3243, "G")


def _read(tmp_path, text, left_out=None):
    path = tmp_path / "x.vcf"
    path.write_text(text)
    return list(read_calls(path, sample="S1", left_out=left_out if left_out is not None else Counter()))


def test_the_level_comes_from_the_field_the_caller_writes(tmp_path):
    left_out = Counter()
    text = HEAD + record(3243, "G", 0.34) + record(100, "A", 0.5, chromosome="chr1", reference="C") + "".join([
        "chrM\t8860\t.\tA\tG\t.\t.\t.\tGT:AD\t1/1:3,997\n", "MT\t263\t.\tA\tG\t.\tPASS\t.\tGT\t1\n",
        "chrM\t8993\t.\tT\tG,C\t.\tPASS\t.\tGT:AF:DP\t0/1/2:0.2,0.7:500\n", "chrM\t11778\t.\tG\tA\t.\tPASS\t.\tGT:AF\t0/0:0.0\n",
        "chrM\t11778\t.\tG\t<DEL>\t.\tPASS\t.\tGT\t0/1\n", record(3243, "G", 0.34)])
    calls = _read(tmp_path, text, left_out)
    assert [(c.position, c.alternate, c.level, c.level_from, c.state) for c in calls] == [
        (3243, "G", 0.34, "AF", "HETEROPLASMIC"), (8860, "G", 0.997, "AD", "HOMOPLASMIC"), (263, "G", 1.0, "GT", "HOMOPLASMIC"),
        (8993, "G", 0.2, "AF", "HETEROPLASMIC"), (8993, "C", 0.7, "AF", "HETEROPLASMIC")]
    assert left_out == {"NOT_CARRIED_BY_THE_SAMPLE": 1, "OTHER_STRUCTURAL_VARIANT": 1, "REPEATED_RECORD": 1}


def test_a_file_made_with_the_old_sequence_is_refused(tmp_path):
    with pytest.raises(MitochondrialFileError, match="hg19"):
        _read(tmp_path, HEAD.replace("length=16569", "length=16571"))
    wrong = "".join(record(p, "A", 1.0, reference={"A": "C", "C": "G", "G": "T", "T": "G"}[genome.sequence()[p - 1]]) for p in (500, 600, 700, 800))
    with pytest.raises(MitochondrialFileError, match="4 of 4"):
        _read(tmp_path, HEAD + wrong)


@pytest.mark.parametrize("entries, kinds, expected", [
    ([], {"tRNA"}, ("VUS", False)),
    ([("PM2", "SUPPORTING")], {"tRNA"}, ("VUS", False)),
    ([("PS4", "STRONG"), ("PP1", "MODERATE"), ("PM6", "SUPPORTING"), ("PS3", "SUPPORTING")], {"tRNA"}, ("LIKELY_PATHOGENIC", False)),
    # As the panel classed m.3243A>G: PS4, PP1 moderate, PS3 supporting, PM6 supporting, PP3 and PP4 give pathogenic.
    ([("PS4", "STRONG"), ("PP1", "MODERATE"), ("PM6", "SUPPORTING"), ("PS3", "SUPPORTING"), ("PP3", "SUPPORTING"), ("PP4", "SUPPORTING")], {"tRNA"}, ("PATHOGENIC", False)),
    ([("BA1", "STANDALONE")], {"mRNA"}, ("BENIGN", False)),
    ([("BA1", "STANDALONE")], set(), ("BENIGN", False)),
    ([("PM2", "SUPPORTING"), ("BP7", "SUPPORTING")], {"mRNA"}, ("VUS", True)),
])
def test_the_class_follows_from_the_criteria(entries, kinds, expected):
    assert criteria.judge(entries, kinds) == expected


@pytest.mark.parametrize("entries, kinds, text", [
    ([("PM3", "MODERATE")], {"mRNA"}, "PM3 does not apply to mitochondrial DNA"), ([("PS3", "STRONG")], {"mRNA"}, "PS3 cannot have the strength strong"),
    ([("PS1", "STRONG")], {"tRNA"}, "PS1 does not apply to this kind of gene"), ([("PM5", "MODERATE")], {"tRNA"}, "PM5 is supporting"),
    ([("PS2", "STRONG"), ("PM6", "MODERATE")], {"mRNA"}, "Only one of PS2, PM6"), ([("PP4", "SUPPORTING")] * 2, {"mRNA"}, "entered twice")])
def test_entries_the_rules_do_not_allow_are_refused(entries, kinds, text):
    with pytest.raises(criteria.CriterionError, match=text):
        criteria.judge(entries, kinds)


@pytest.fixture
def population(tmp_path):
    return MitoFrequencies.read(gnomad(tmp_path / "g.vcf.bgz"))


def _call(tmp_path, *arguments, **named):
    return _read(tmp_path, HEAD + record(*arguments, **named))[0]


@pytest.mark.parametrize("arguments, named, known, reason, codes", [
    ((3243, "G", 0.34), {}, True, "CANDIDATE", ["PM2"]),
    ((3243, "G", 0.04), {}, True, "CANDIDATE", ["PM2"]),                       # known for disease: shown however low
    ((3243, "G", 0.04), {}, False, "LOW_LEVEL", ["PM2"]),
    ((11778, "A", 0.99), {}, True, "CANDIDATE", []),
    ((11778, "A", 0.99), {"filters": "weak_evidence"}, True, "CANDIDATE", []),
    ((5000, "C", 0.99), {"filters": "weak_evidence"}, False, "FILTERED_BY_THE_CALLER", ["PM2"]),
    ((8860, "G", 1.0), {}, False, "COMMON", ["BA1"]),
    ((3394, "C", 1.0), {}, False, "COMMON", ["BS1"]),
    ((16126, "C", 1.0), {}, False, "NO_GENE", ["PM2"]),
    ((8993, "G", 0.8), {}, False, "CANDIDATE", ["PM2"]),
    ((8529, "A", 1.0), {}, False, "CANDIDATE", ["PM2", "PVS1"]),
])
def test_what_is_proposed_and_who_is_looked_at(tmp_path, population, arguments, named, known, reason, codes):
    found = evaluate(_call(tmp_path, *arguments, **named), population=population, known_disease=known)
    assert (found.reason, [p.code for p in found.proposals]) == (reason, codes)


def test_a_stop_near_the_end_weighs_less(tmp_path, population):
    def strength(position, alternate):
        return next(p.strength for p in evaluate(_call(tmp_path, position, alternate, 1.0), population=population).proposals if p.code == "PVS1")

    early = next(p for p in range(5904, 5990) if any(e.term == "stop_gained" for e in genome.effects(p, genome.sequence()[p - 1], "A" if genome.sequence()[p - 1] != "A" else "T")))
    late = next(p for p in range(7400, 7442) if any(e.term == "stop_gained" for e in genome.effects(p, genome.sequence()[p - 1], "A" if genome.sequence()[p - 1] != "A" else "T")))
    assert [strength(p, "A" if genome.sequence()[p - 1] != "A" else "T") for p in (early, late)] == ["STRONG", "MODERATE"]


def test_notes_name_what_a_person_must_check_and_have_an_arabic_form(tmp_path, population):
    from backend.app.reporting.arabic import translate

    knowledge = Knowledge(population, ClinVar(), {}, {})
    notes = []
    for arguments, named in (((3243, "G", 0.04), {"filters": "weak_evidence"}), ((3243, "T", 0.5), {}), ((8993, "G", 0.8), {}), ((8993, "A", 0.8), {}), ((11778, "A", 1.0), {}),
                             ((310, "C", 0.4), {}), ((4472, "C", 1.0), {})):
        call = _call(tmp_path, *arguments, **named)
        found = evaluate(call, population=population, known_disease=arguments[0] == 3243, neighbors=neighbors(knowledge, call.position, call.reference, call.alternate))
        notes += found.notes + [p.reason for p in found.proposals]
    text = " | ".join(notes)
    for expected in ("below the limit of 10%", "in the cell nucleus", "marked this call as doubtful (weak_evidence)", "ClinVar lists m.3243A>G at the same base as Pathogenic. Look at PM5",
                     "m.8993T>C p.(Leu156Pro) at the same amino acid as Pathogenic/Likely pathogenic. Look at PM5", "Marker of a haplogroup", "often wrong", "MitoTIP: possibly pathogenic",
                     "need APOGEE", "No agreed rule"):
        assert expected in text
    assert [n for n in notes if translate(n) == n] == []


def test_only_a_reviewed_class_of_clinvar_counts_as_known():
    clinvar = ClinVar()
    ask = lambda *place: disease_class(clinvar.query_variant(chromosome="MT", position=place[0], reference=place[1], alternate=place[2]))  # noqa: E731
    assert ask(3243, "A", "G") == "Pathogenic" and ask(3244, "G", "A") is None and ask(100, "G", "A") is None
