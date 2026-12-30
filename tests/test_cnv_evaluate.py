"""Which points the installed data give, on invented genes whose answer can be worked out by hand."""
import pytest

from backend.app.cnv.calls import CnvCall
from backend.app.cnv.evaluate import evaluate
from backend.app.cnv.points import score
from backend.app.cnv.sources import DosageMap, GeneModel, PopulationCnv, SourceError, _population_record
from tests.cnv_data import dosage, write_sources


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    mane, genes, regions = write_sources(tmp_path_factory.mktemp("cnv"), extra_genes=40)
    return GeneModel.read(mane), DosageMap.read(genes, regions)


def _call(kind, chromosome, start, end):
    return CnvCall(kind, chromosome, start, end, "<DEL>" if kind == "LOSS" else "<DUP>", None, "0/1", None, "HETEROZYGOUS", None, "PASS")


def _run(data, kind, chromosome, start, end, population=None):
    found = evaluate(_call(kind, chromosome, start, end), genes=data[0], dosage=data[1], population=population)
    return found, {p.code: p.points for p in found.proposals}


@pytest.mark.parametrize("name,start,end,code,points", [
    ("whole gene", 900, 5300, "2A", 100), ("5' end with coding sequence", 900, 2500, "2C-1", 90), ("5' end, untranslated only", 900, 1040, "2C-2", 0),
    ("3' end, several exons", 2500, 6000, "2D-4", 90), ("last exon only", 4500, 6000, "2D-3", 30), ("3' untranslated only", 5150, 6000, "2D-1", 0),
    ("exon 2, 100 bases: frame lost", 1900, 2200, "2E", 90), ("exon 4, 99 bases: frame kept, 22% of the protein", 3900, 4200, "2E", 45),
    ("intron only", 1200, 1900, "2E", 0)])
def test_losses_in_a_haploinsufficient_gene(data, name, start, end, code, points):
    _, found = _run(data, "LOSS", "1", start, end)
    assert {c: p for c, p in found.items() if c.startswith("2")} == {code: points}, name


@pytest.mark.parametrize("start,end,code", [(13500, 15000, "2C-1"), (14060, 15000, "2C-2"), (10000, 12500, "2D-4"), (10000, 11050, "2D-1"), (10000, 11500, "2D-3")])
def test_the_start_of_a_gene_on_the_other_strand_is_at_its_right_end(data, start, end, code):
    _, found = _run(data, "LOSS", "1", start, end)
    assert code in found


def test_regions(data):
    assert _run(data, "LOSS", "6", 9000, 21000)[1]["2A"] == 100
    found, points = _run(data, "LOSS", "6", 10500, 21000)
    partial = next(p for p in found.proposals if p.code == "2B")
    assert points["2B"] == 0 and "95%" in partial.reason and partial.check
    assert _run(data, "LOSS", "7", 20000, 30000)[1]["2F"] == -100 and _run(data, "LOSS", "7", 5000, 30000)[1]["2G"] == 0
    assert _run(data, "GAIN", "6", 9000, 21000)[1]["2A"] == 100
    assert _run(data, "GAIN", "7", 10001, 90000)[1]["2C"] == -100 and _run(data, "GAIN", "7", 5000, 95000)[1]["2F"] == -100


def test_gains(data):
    assert _run(data, "GAIN", "3", 900, 1400)[1]["2A"] == 100
    assert _run(data, "GAIN", "3", 900, 1150)[1]["2B"] == 0
    assert _run(data, "GAIN", "1", 900, 5300)[1]["2H"] == 0                       # a haploinsufficient gene with a third copy
    assert _run(data, "GAIN", "1", 1900, 2200)[1]["2I"] == 45 and _run(data, "GAIN", "1", 3900, 4200)[1]["2I"] == 0
    assert "2J" in _run(data, "GAIN", "1", 2500, 9000)[1] and "2L" in _run(data, "GAIN", "2", 1150, 3000)[1]


def test_the_number_of_genes_and_no_gene(data):
    found, points = _run(data, "LOSS", "4", 1, 36_000)
    assert len(found.genes) == 36 and points["3C"] == 90 and score("LOSS", points.items()).result == "LIKELY_PATHOGENIC"
    _, empty = _run(data, "LOSS", "9", 1000, 2000)
    assert empty == {"1B": -60, "3A": 0}


def test_a_gene_that_only_clingen_names_is_not_overlooked(data):
    assert _run(data, "LOSS", "5", 900, 2100)[1]["2A"] == 100
    assert _run(data, "LOSS", "5", 900, 1500)[1]["2B"] == 0


def test_a_recessive_gene_points_to_the_other_copy(data):
    found, _ = _run(data, "LOSS", "2", 5000, 5400)
    assert found.notes == ["Genes of recessive diseases: REC. Look for a variant on the other copy"] and not any(p.code.startswith("2") for p in found.proposals)


def _population(start, end, frequency):
    return PopulationCnv("2", start, end, "LOSS", "P1", frequency, 10, 1000)


def test_only_a_population_variant_that_covers_the_call_and_its_coding_sequence_counts(data):
    assert _run(data, "LOSS", "2", 1000, 1400, [_population(900, 1500, 0.02)])[1]["4O"] == -100
    for other in (_population(900, 1500, 0.01), _population(1210, 1500, 0.5), _population(1160, 1500, 0.5)):   # not above 1 %, elsewhere, coding part missing
        assert "4O" not in _run(data, "LOSS", "2", 1000, 1400, [other])[1]
    found, _ = _run(data, "LOSS", "2", 1000, 1400, [_population(900, 1500, 0.005)])
    assert found.population.frequency == 0.005
    assert _run(data, "LOSS", "2", 1000, 1400, [])[0].population is None


def test_a_frequent_loss_is_not_harmless_when_both_copies_or_a_recessive_gene_are_lost(data):
    """The loss of STRC is carried by more than 1 % of people; on both copies it causes deafness (found with ClinVar)."""
    from dataclasses import replace

    often = PopulationCnv("2", 4900, 5500, "LOSS", "P2", 0.02, 20, 1000, 0)
    found, points = _run(data, "LOSS", "2", 5000, 5400, [often])
    assert points["4O"] == 0 and not found.is_common and "REC known for disease" in next(p.reason for p in found.proposals if p.code == "4O")
    both = replace(_call("LOSS", "2", 1000, 1400), zygosity="HOMOZYGOUS_ALTERNATE")

    def points_with(homozygotes):
        often = PopulationCnv("2", 900, 1500, "LOSS", "P1", 0.3, 300, 1000, homozygotes)
        return {p.code: p.points for p in evaluate(both, genes=data[0], dosage=data[1], population=[often]).proposals}["4O"]

    assert evaluate(both, genes=data[0], dosage=data[1], population=None).notes[0].startswith("Both copies are missing: PLAIN.")
    assert points_with(1) == 0 and points_with(60) == -100


def test_records_of_gnomad_sv():
    """The two forms in gnomAD 4.1: a deletion with allele numbers, and a site with several copy numbers."""
    deletion = "25267000 25335163 id PASS DEL 38000 125000 0.3028 5000 . . . .".split()
    record = _population_record(deletion, "1", "LOSS")
    assert (record.start, record.end, record.frequency, record.counts_people) == (25267001, 25335163, 0.3028, False)
    several = "100 900 id MULTIALLELIC CNV . . . . 0,1,2,3 0.01,0.04,0.9,0.05 10,40,900,50 1000".split()
    assert _population_record(several, "1", "LOSS").frequency == pytest.approx(0.05) and _population_record(several, "1", "GAIN").count == 50
    assert _population_record(several, "X", "LOSS") is None
    assert _population_record([*deletion[:3], "HIGH_NCR", *deletion[4:]], "1", "LOSS") is None


def test_files_that_are_not_as_published_are_refused(tmp_path):
    good = dosage(tmp_path / "g.tsv", [("A", "1", "chr1:1-9", "3", "0")])
    regions = dosage(tmp_path / "r.tsv", [("ISCA-1", "x", "chr1:1-9", "3", "0")], regions=True)
    assert DosageMap.read(good, regions).release == "2026-12-20"
    for text, reason in (("3\t", "unknown dosage score"), ("GRCh38 (hg38)", "genome version"), ("Triplosensitivity Score", "no column")):
        changed = {"3\t": "7\t", "GRCh38 (hg38)": "?", "Triplosensitivity Score": "Other"}[text]
        (tmp_path / "bad.tsv").write_text(good.read_text().replace(text, changed))
        with pytest.raises(SourceError, match=reason):
            DosageMap.read(tmp_path / "bad.tsv", regions)
    with pytest.raises(SourceError):
        DosageMap.read(regions, good)
