"""Two calls of one patient that only mean something together."""
from types import SimpleNamespace
from uuid import uuid4

import pytest

from backend.app.domain.neighbour_variants import compare
from backend.app.evidence.engine import EvidenceEngine


def v(position, reference, alternate, codons=None, number=None, terms=("missense_variant",), genotype="0/1", phase_set=None, transcript="ENST1"):
    consequence = {"transcript_id": transcript, "consequence_terms": list(terms), "codons": codons, "protein_start": number, "protein_end": number}
    return (SimpleNamespace(id=uuid4(), chromosome="1", position=position, reference=reference, alternate=alternate),
            {"transcript": transcript, "hgvs_consequences": [consequence]},
            {"genotype": genotype, "phase_set": phase_set,
             "zygosity": "HOMOZYGOUS" if genotype in {"1/1", "1|1"} else "HETEROZYGOUS"})


def test_two_changes_of_one_codon_are_read_together():
    # A stop codon that is none (TAG with TGG), and a missense change that is a stop (TAC with TAA).
    found = compare(*v(100, "C", "T", "Cag/Tag", 7, ("stop_gained",), "0|1", 100), *v(101, "A", "G", "cAg/cGg", 7, genotype="0|1", phase_set=100))
    assert (found.alone, found.together, found.phase) == ("p.Gln7Ter", "p.Gln7Trp", "SAME_COPY")
    found = compare(*v(100, "C", "A", "tCc/tAc", 9), *v(101, "C", "A", "tcC/tcA", 9, ("synonymous_variant",)))
    assert (found.alone, found.together, found.phase) == ("p.Ser9Tyr", "p.Ser9Ter", "UNKNOWN")
    assert "Alone: p.Ser9Tyr; both together: p.Ser9Ter." in found.statement()


@pytest.mark.parametrize("other", [
    v(101, "C", "A", "tcC/tcA", 9, genotype="1|0", phase_set=100),          # the caller put it on the other copy
    v(102, "G", "A", "Gac/Aac", 10, genotype="0|1", phase_set=100),         # next codon
    v(101, "C", "A", "tcC/tcA", 9, transcript="ENST2"),                     # another transcript
])
def test_no_note_when_they_have_nothing_to_do_with_each_other(other):
    assert compare(*v(100, "C", "A", "tCc/tAc", 9, genotype="0|1", phase_set=100), *other) is None


def test_two_frameshifts_that_restore_the_frame():
    one, two = v(100, "CA", "C", terms=("frameshift_variant",)), v(130, "G", "GT", terms=("frameshift_variant",))
    note = compare(*one, *two)
    assert note.kind == "FRAME_RESTORED" and "it is not known" in note.statement()
    assert compare(*one, *v(130, "GTT", "G", terms=("frameshift_variant",))).kind == "FRAME_RESTORED"
    assert compare(*one, *v(130, "GT", "G", terms=("frameshift_variant",))) is None    # still out of frame
    record = EvidenceEngine().build_neighbour_evidence([note])[0]
    assert record.direction == "NEUTRAL" and record.payload["other_variant"] == "chr1:130 G>GT"


def test_two_synonymous_changes_that_change_the_protein_together_are_found_while_the_file_is_annotated():
    """CTA to TTA and to CTT: both leucine, together phenylalanine. Alone neither would ever be a candidate."""
    from backend.app.domain.candidate_scope import SAME_CODON_CHANGE, can_be_candidate
    from backend.app.domain.neighbour_variants import CodonPairs

    pairs = CodonPairs()

    def add(variant, normalized, _call):
        return pairs.add(f"k{variant.position}", {"chr": "1", "pos": variant.position, "ref": variant.reference, "alt": variant.alternate}, normalized)
    synonymous = ("synonymous_variant",)
    # AGA (Arg) to CGA and to AGG are both Arg; both together CGG are Arg as well: nothing to report.
    assert add(*v(200, "A", "C", "Aga/Cga", 5, synonymous)) == ()
    assert add(*v(202, "A", "G", "agA/agG", 5, synonymous)) == ()
    # CTA (Leu) to TTA and to CTT are both Leu; both together TTT are Phe.
    assert add(*v(300, "C", "T", "Cta/Tta", 9, synonymous)) == ()
    assert add(*v(302, "A", "T", "ctA/ctT", 9, synonymous)) == ("k302", "k300")
    assert add(*v(305, "A", "T", "ctA/ctT", 10, synonymous)) == ()
    assert can_be_candidate({"effect": "synonymous_variant", SAME_CODON_CHANGE: True})
    assert not can_be_candidate({"effect": "synonymous_variant"})


@pytest.mark.parametrize(("genotype", "same"), [("1/1", True), ("1", True), ("1/2", False), ("0/1", False)])
def test_the_genotype_names_of_the_vcf_reader_are_understood(genotype, same):
    from backend.app.domain.neighbour_variants import phase_of
    from backend.app.domain.vcf import _zygosity

    calls = {"genotype": genotype, "zygosity": _zygosity(genotype)}, {"genotype": "0/1", "zygosity": _zygosity("0/1")}
    assert phase_of(*calls) == ("SAME_COPY" if same else "UNKNOWN")
