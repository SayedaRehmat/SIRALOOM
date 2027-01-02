"""NMD: the place of the new stop decides. VEP's plugin looks at the variant only: 9 % of random one-base deletions were wrong."""
import pytest

from backend.app.adapters.annotation.normalizer import normalize_annotation_payload
from backend.app.domain.nmd import breaks_down, new_stop_codon


@pytest.mark.parametrize("text, codon", [
    ("ENSP00000350283.3:p.Gln1756ProfsTer74", 1829), ("p.(Ala402CysfsTer21)", 422), ("p.Arg404Ter", 404), ("p.Lys5SerfsTer?", "NONE"),
    ("p.Arg97Gln", None), ("p.Ter100GlnextTer5", None), (None, None)])
def test_the_codon_of_the_new_stop(text, codon):
    assert new_stop_codon(text) == codon


def _raw(transcript, protein, ref="C", alt="T", effect="frameshift_variant", flag=None):
    return {"transcript": transcript, "hgvsp": protein, "ref": ref, "alt": alt, "effect": effect, "predictors": {"NMD": {"nmd": flag} if flag else None}}


def _nmd(*args, **more):
    return normalize_annotation_payload("VEP", _raw(*args, **more))["nmd"]


def test_brca1_5266dup_stops_in_the_last_exon_although_the_variant_does_not():
    found = _nmd("ENST00000357654.9", "ENSP00000350283.3:p.Gln1756ProfsTer74", ref="T", alt="TG")
    assert found["predicted"] is False and "last exon" in found["reason"]


def test_an_early_stop_is_broken_down():
    found = _nmd("ENST00000375687.10", "ENSP00000364839.4:p.Arg404Ter", effect="stop_gained")
    assert found["predicted"] is True and "507 bases" in found["reason"]


@pytest.mark.parametrize("codon, expected", [(1805, True), (1806, False), (1822, False), (1823, False)])
def test_the_last_fifty_bases(codon, expected):       # BRCA1: the last junction lies after c.5467
    assert breaks_down("ENST00000357654.9", f"p.Arg{codon}Ter")[0] is expected


def test_without_the_facts_nothing_is_assumed():
    assert _nmd("ENST00000375687.10", None)["predicted"] is None                       # a deletion over the edge of an exon
    assert _nmd("ENST00000000001.1", "p.Arg4Ter", effect="stop_gained")["predicted"] is None
    assert _nmd("ENST00000375687.10", "p.Lys5SerfsTer?")["predicted"] is None
    assert _nmd("ENST00000375687.10", "p.Arg4Ter", effect="stop_gained", flag="NMD_escaping_variant")["predicted"] is False
    assert _nmd("ENST00000375687.10", None, effect="splice_donor_variant")["predicted"] is None
