"""Chromosome-name harmonisation: same sequence under another name is renamed, a different build is refused."""

import gzip

import pytest

from backend.app.domain.contig_harmonization import (
    ContigHarmonizationError,
    harmonize_contig_names,
    plan_contig_harmonization,
)

GRCH38 = {f"chr{n}": 1000 + n for n in range(1, 23)} | {"chrX": 2000, "chrY": 3000, "chrM": 16569}
GRCH38["chr1"] = 248_956_422
GRCH37_CHR1 = 249_250_621

HEADER = "##fileformat=VCFv4.2\n"
COLUMNS = "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tS1\n"


def _vcf(tmp_path, contigs, records, *, gz=False, name="in.vcf"):
    text = HEADER + "".join(contigs) + COLUMNS + "".join(
        f"{chrom}\t{pos}\t.\tA\tG\t50\tPASS\t.\tGT\t0/1\n" for chrom, pos in records
    )
    path = tmp_path / (name + (".gz" if gz else ""))
    if gz:
        with gzip.open(path, "wt") as handle:
            handle.write(text)
    else:
        path.write_text(text)
    return path


def test_ensembl_names_are_renamed_to_reference_names(tmp_path):
    vcf = _vcf(
        tmp_path,
        ["##contig=<ID=1,length=248956422>\n", "##contig=<ID=X,length=2000>\n", "##contig=<ID=MT,length=16569>\n"],
        [("1", 100), ("X", 5), ("MT", 7)],
        gz=True,
    )
    plan = harmonize_contig_names(vcf, GRCH38, "GRCh38", tmp_path / "out")
    assert plan.mapping == {"1": "chr1", "X": "chrX", "MT": "chrM"}
    assert plan.records_renamed == 3
    with gzip.open(plan.output_path, "rt") as handle:
        text = handle.read()
    assert "##contig=<ID=chr1,length=248956422>" in text
    assert [line.split("\t")[0] for line in text.splitlines() if not line.startswith("#")] == ["chr1", "chrX", "chrM"]
    assert vcf.read_bytes()  # delivered file untouched
    with gzip.open(vcf, "rt") as handle:
        assert "\n1\t100" in handle.read()


def test_names_already_matching_are_not_rewritten(tmp_path):
    vcf = _vcf(tmp_path, ["##contig=<ID=chr1,length=248956422>\n"], [("chr1", 100)])
    plan = harmonize_contig_names(vcf, GRCH38, "GRCh38", tmp_path / "out")
    assert not plan.applied and plan.output_path is None


@pytest.mark.parametrize("name", ["NC_000001.11", "CM000663.2", "Chr1", "CHR1"])
def test_refseq_genbank_and_case_variants_of_the_same_build(tmp_path, name):
    vcf = _vcf(tmp_path, [], [(name, 100)])
    plan = plan_contig_harmonization(vcf, GRCH38, "GRCh38")
    assert plan.mapping == {name: "chr1"}


def test_accession_of_another_build_is_never_renamed(tmp_path):
    vcf = _vcf(tmp_path, [], [("NC_000001.10", 100)])  # GRCh37 chromosome 1
    plan = plan_contig_harmonization(vcf, GRCH38, "GRCh38")
    assert plan.mapping == {}
    assert plan.unresolved == ["NC_000001.10"]


def test_declared_length_of_another_build_is_refused_with_reason(tmp_path):
    vcf = _vcf(tmp_path, [f"##contig=<ID=1,length={GRCH37_CHR1}>\n"], [("1", 100)])
    with pytest.raises(ContigHarmonizationError) as exc:
        plan_contig_harmonization(vcf, GRCH38, "GRCh38")
    assert exc.value.code == "VCF_CONTIG_LENGTH_MISMATCH"
    assert "different genome build" in str(exc.value)


def test_hg19_mitochondrion_is_not_rcrs(tmp_path):
    vcf = _vcf(tmp_path, ["##contig=<ID=M,length=16571>\n"], [("M", 10)])
    with pytest.raises(ContigHarmonizationError) as exc:
        plan_contig_harmonization(vcf, GRCH38, "GRCh38")
    assert exc.value.code == "VCF_CONTIG_LENGTH_MISMATCH"


@pytest.mark.parametrize("order", [[("1", 5), ("chr1", 9)], [("chr1", 9), ("1", 5)]])
def test_file_using_two_names_for_one_chromosome_is_refused(tmp_path, order):
    vcf = _vcf(tmp_path, [], order)
    with pytest.raises(ContigHarmonizationError) as exc:
        plan_contig_harmonization(vcf, GRCH38, "GRCh38")
    assert exc.value.code == "CONTIG_NAMING_MIXED"


def test_header_only_contigs_of_alignment_reference_do_not_block(tmp_path):
    # b37 header lists decoys and a differently sized contig nobody calls on.
    vcf = _vcf(
        tmp_path,
        ["##contig=<ID=1,length=248956422>\n", "##contig=<ID=hs37d5,length=35477943>\n",
         "##contig=<ID=Y,length=59373566>\n", "##contig=<ID=chr2,length=1002>\n", "##contig=<ID=2,length=1002>\n"],
        [("1", 100)],
    )
    plan = harmonize_contig_names(vcf, GRCH38, "GRCh38", tmp_path / "out")
    assert plan.mapping == {"1": "chr1"}
    with gzip.open(plan.output_path, "rt") as handle:
        contigs = [line for line in handle if line.startswith("##contig")]
    ids = [line.split("ID=")[1].split(",")[0] for line in contigs]
    assert len(ids) == len(set(ids))  # no duplicate contig declarations after renaming


def test_non_primary_contigs_are_left_for_routing(tmp_path):
    vcf = _vcf(tmp_path, [], [("1", 100), ("GL000192.1", 5), ("HLA-A*01:01:01:01", 3)])
    plan = plan_contig_harmonization(vcf, GRCH38, "GRCh38")
    assert plan.mapping == {"1": "chr1"}
    assert sorted(plan.unresolved) == ["GL000192.1", "HLA-A*01:01:01:01"]


def test_reference_with_ensembl_names_receives_ucsc_file(tmp_path):
    ensembl = {str(n): 1000 + n for n in range(1, 23)} | {"X": 2000, "Y": 3000, "MT": 16569}
    vcf = _vcf(tmp_path, [], [("chr7", 3), ("chrM", 4), ("chrX", 5)])
    plan = plan_contig_harmonization(vcf, ensembl, "GRCh38")
    assert plan.mapping == {"chr7": "7", "chrM": "MT", "chrX": "X"}


def test_ambiguous_reference_is_refused(tmp_path):
    reference = dict(GRCH38) | {"1": 248_956_422}
    vcf = _vcf(tmp_path, [], [("CHR1", 1)])
    with pytest.raises(ContigHarmonizationError) as exc:
        plan_contig_harmonization(vcf, reference, "GRCh38")
    assert exc.value.code == "CONTIG_NAMING_AMBIGUOUS"
