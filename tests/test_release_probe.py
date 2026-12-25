"""New data releases are accepted by what they contain (known-answer probes), not refused by name."""
from __future__ import annotations

import shutil
import sqlite3
import subprocess
from types import SimpleNamespace

import pytest

from backend.app.adapters.evidence.clinvar import _variant_key
from backend.app.adapters.population.gnomad import LocalGnomADTabixProvider
from backend.app.domain.release_probe import (
    CLINVAR_KNOWN_ANSWERS,
    GNOMAD_KNOWN_ANSWERS,
    probe_clinvar_index,
    probe_gnomad,
)

needs_tabix = pytest.mark.skipif(not (shutil.which("bgzip") and shutil.which("tabix")), reason="htslib not installed")


def _gnomad(tmp_path, *, suffix="_joint", info_ids=("AC", "AN", "AF", "nhomalt"), afs=None, renamed=False):
    afs = afs or {"rs1801133": 0.3, "C282Y": 0.03, "rs429358": 0.15, "F508del": 0.007}
    header = ["##fileformat=VCFv4.2"]
    for base in info_ids:
        header.append(f'##INFO=<ID={base}{suffix},Number=A,Type=Float,Description="x">')
    for contig in ("chr1", "chr6", "chr7", "chr19"):
        header.append(f"##contig=<ID={contig},length=250000000>")
    header.append("#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO")
    rows = []
    for (chrom, pos, ref, alt, _label, _range), af in zip(GNOMAD_KNOWN_ANSWERS, afs.values()):
        an = 1_000_000
        ac = int(af * an)
        key = "AlleleCount" if renamed else f"AC{suffix}"
        rows.append((chrom, pos, f"{chrom}\t{pos}\t.\t{ref}\t{alt}\t.\tPASS\t{key}={ac};AN{suffix}={an};AF{suffix}={ac / an:.6e};nhomalt{suffix}=0"))
    order = {"chr1": 1, "chr6": 6, "chr7": 7, "chr19": 19}
    rows.sort(key=lambda r: (order[r[0]], r[1]))
    plain = tmp_path / "gnomad.vcf"
    plain.write_text("\n".join(header + [r[2] for r in rows]) + "\n")
    subprocess.run(["bgzip", "-f", str(plain)], check=True)
    subprocess.run(["tabix", "-p", "vcf", f"{plain}.gz"], check=True)
    return SimpleNamespace(
        provider_id=LocalGnomADTabixProvider.provider_id, provider_version=LocalGnomADTabixProvider.provider_version,
        access_method="LOCAL", location=f"{plain}.gz", toolchain={"field_suffix": suffix}, dataset="joint",
        execution_scope="RELEASE_PROBE",
    )


@needs_tabix
def test_new_gnomad_release_with_the_known_layout_passes(tmp_path):
    probe = probe_gnomad(_gnomad(tmp_path))
    assert probe["status"] == "PASS", probe
    assert all(v["outcome"] == "EXPECTED" for v in probe["variants"])


@needs_tabix
def test_release_with_renamed_fields_is_blocked_with_reason(tmp_path):
    probe = probe_gnomad(_gnomad(tmp_path, info_ids=("AlleleCount", "AN", "AF", "nhomalt"), renamed=True))
    assert probe["status"] == "BLOCKED"
    assert "GNOMAD_RELEASE_FIELDS_MISSING" in probe["blockers"]
    assert probe["missing_info_fields"] == ["AC_joint"]


@needs_tabix
def test_implausible_known_frequency_goes_to_the_director_not_a_block(tmp_path):
    probe = probe_gnomad(_gnomad(tmp_path, afs={"a": 0.9, "b": 0.03, "c": 0.15, "d": 0.007}))
    assert probe["status"] == "REVIEW"
    assert probe["blockers"] == []
    assert "MTHFR" in probe["review"][0]


def _clinvar(tmp_path, rows):
    path = tmp_path / "clinvar.sqlite"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE clinvar_records (variant_key TEXT, record_type TEXT, classification TEXT)")
        db.executemany("INSERT INTO clinvar_records VALUES (?, ?, ?)", rows)
    return path


def _filler(n, classification="Benign"):
    return [(f"GRCh38|chr2|{i}|A|G", "VCV", classification) for i in range(n)]


def test_clinvar_release_with_known_answers_passes(tmp_path):
    known = [(_variant_key("GRCh38", c, p, r, a), "VCV", "Pathogenic") for c, p, r, a, *_ in CLINVAR_KNOWN_ANSWERS]
    probe = probe_clinvar_index(_clinvar(tmp_path, known + _filler(100_001)), "GRCh38")
    assert probe["status"] == "PASS", probe


def test_clinvar_layout_read_with_empty_classifications_is_blocked(tmp_path):
    probe = probe_clinvar_index(_clinvar(tmp_path, _filler(1000, classification="")), "GRCh38")
    assert probe["blockers"] == ["CLINVAR_RELEASE_CLASSIFICATIONS_UNREADABLE"]


def test_clinvar_changed_known_answer_is_listed_for_review(tmp_path):
    known = [(_variant_key("GRCh38", c, p, r, a), "VCV", "Pathogenic") for c, p, r, a, *_ in CLINVAR_KNOWN_ANSWERS]
    known[2] = (known[2][0], "VCV", "Conflicting classifications of pathogenicity")
    probe = probe_clinvar_index(_clinvar(tmp_path, known + _filler(100_001)), "GRCh38")
    assert probe["status"] == "REVIEW" and probe["blockers"] == []
    assert "HFE" in probe["review"][0]


def test_full_clinvar_release_missing_every_known_variant_is_blocked(tmp_path):
    probe = probe_clinvar_index(_clinvar(tmp_path, _filler(100_001)), "GRCh38")
    assert "CLINVAR_RELEASE_KNOWN_VARIANTS_NOT_FOUND" in probe["blockers"]


# ---- every other source ---------------------------------------------------------------------------

from backend.app.domain.release_probe import (
    probe_clingen_gene_validity,
    probe_clingen_variant_pathogenicity,
    probe_hgmd,
    probe_hpo_annotations,
    probe_hpo_ontology,
    probe_omim,
    probe_score_file,
)


def _tabix_tsv(tmp_path, name, header, rows, *, seq_col=1, pos_col=2):
    plain = tmp_path / f"{name}.tsv"
    plain.write_text(header + "\n" + "\n".join(rows) + "\n")
    subprocess.run(["bgzip", "-f", str(plain)], check=True)
    subprocess.run(["tabix", "-f", "-s", str(seq_col), "-b", str(pos_col), "-e", str(pos_col), "-c", "#",
                    f"{plain}.gz"], check=True)
    return f"{plain}.gz"


@needs_tabix
@pytest.mark.parametrize(("plugin", "header", "row", "status"), [
    ("REVEL", "#chr\tpos\tref\talt\tREVEL", "7\t117559600\tA\tG\t0.82", "PASS"),
    ("AlphaMissense", "#CHROM\tPOS\tREF\tALT\tgenome\tam_pathogenicity\tam_class",
     "chr7\t117559600\tA\tG\thg38\t0.91\tlikely_pathogenic", "PASS"),
    ("CADD", "#Chrom\tPos\tRef\tAlt\tRawScore\tPHRED", "7\t117559600\tA\tG\t5.1\t28.4", "PASS"),
    # A new release that renamed the score column: every variant would silently get no score.
    ("REVEL", "#chr\tpos\tref\talt\tREVEL_score_v2", "7\t117559600\tA\tG\t0.82", "BLOCKED"),
    # A new release on another scale (0-100): every score would be read wrongly.
    ("REVEL", "#chr\tpos\tref\talt\tREVEL", "7\t117559600\tA\tG\t82", "BLOCKED"),
])
def test_predictor_score_file_of_any_release(tmp_path, plugin, header, row, status):
    path = _tabix_tsv(tmp_path, plugin, header, [row])
    assert probe_score_file(plugin, "file", path)["status"] == status


@needs_tabix
def test_spliceai_vcf_layout(tmp_path):
    vcf = tmp_path / "spliceai.vcf"
    vcf.write_text(
        "##fileformat=VCFv4.0\n##INFO=<ID=SpliceAI,Number=.,Type=String,Description=\"x\">\n"
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
        "7\t117559600\t.\tA\tG\t.\t.\tSpliceAI=G|CFTR|0.01|0.00|0.92|0.00|-3|20|1|-4\n"
    )
    subprocess.run(["bgzip", "-f", str(vcf)], check=True)
    subprocess.run(["tabix", "-f", "-p", "vcf", f"{vcf}.gz"], check=True)
    assert probe_score_file("SpliceAI", "snv", f"{vcf}.gz")["status"] == "PASS"


class _Omim:
    def __init__(self, table):
        self.table = table

    def query_gene(self, *, gene):
        return [SimpleNamespace(phenotype_mim=m) for m in self.table.get(gene, [])]


def test_omim_known_answers():
    assert probe_omim(_Omim({"CFTR": ["219700"], "FBN1": ["154700"], "HBB": ["603903"]}))["status"] == "PASS"
    changed = probe_omim(_Omim({"CFTR": ["219700"], "FBN1": ["154700"], "HBB": []}))
    assert changed["status"] == "REVIEW"
    assert probe_omim(_Omim({}))["blockers"] == ["OMIM_KNOWN_GENES_NOT_FOUND"]


def test_hgmd_known_answer_and_unreadable_layout():
    class Good:
        def query_variant(self, **_):
            return [SimpleNamespace(variant_class="DM")]

    class Broken:
        def query_variant(self, **_):
            raise ValueError("INFO layout changed")

    assert probe_hgmd(Good())["status"] == "PASS"
    assert probe_hgmd(Broken())["blockers"] == ["HGMD_RELEASE_UNREADABLE"]

    class Empty:
        def query_variant(self, **_):
            return []
    assert probe_hgmd(Empty())["blockers"] == ["HGMD_KNOWN_VARIANT_NOT_FOUND"]


def test_hpo_ontology_release(tmp_path):
    terms = "".join(f"[Term]\nid: HP:{i:07d}\nname: term {i}\nis_a: HP:0000118\n\n" for i in range(2000, 3200))
    obo = tmp_path / "hp.obo"
    obo.write_text(
        "format-version: 1.2\ndata-version: hp/releases/2026-12-01\nontology: hp.obo\n\n"
        "[Term]\nid: HP:0000001\nname: All\n\n[Term]\nid: HP:0000118\nname: Phenotypic abnormality\nis_a: HP:0000001\n\n"
        "[Term]\nid: HP:0001250\nname: Seizure\nis_a: HP:0000118\n\n"
        "[Term]\nid: HP:0001738\nname: Exocrine pancreatic insufficiency\nis_a: HP:0000118\n\n" + terms
    )
    assert probe_hpo_ontology(obo)["status"] == "PASS"
    broken = tmp_path / "broken.obo"
    broken.write_text("format-version: 1.2\n\n[Term]\nid: HP:0000001\nname: All\n")
    assert probe_hpo_ontology(broken)["status"] == "BLOCKED"


def test_hpo_annotations_release(tmp_path):
    header = ("#version: 2026-12-01\n#hpo-version: http://purl.obolibrary.org/obo/hp/releases/2026-12-01/hp.json\n"
              "database_id\tdisease_name\tqualifier\thpo_id\treference\tevidence\tonset\tfrequency\tsex\t"
              "modifier\taspect\tbiocuration\n")
    rows = "".join(f"{d}\tX\t\tHP:{i:07d}\tPMID:1\tPCS\t\t\t\t\tP\tHPO:c[2026-01-01]\n"
                   for d in ("OMIM:219700", "OMIM:154700") for i in range(1250, 1260))
    path = tmp_path / "phenotype.hpoa"
    path.write_text(header + rows)
    assert probe_hpo_annotations(path)["status"] == "PASS"
    empty = tmp_path / "empty.hpoa"
    empty.write_text(header)
    assert probe_hpo_annotations(empty)["status"] == "BLOCKED"


def test_clingen_gene_validity_release(tmp_path):
    def assertion(disease, classification):
        return SimpleNamespace(disease=disease, classification=classification)

    class Provider:
        def __init__(self, table):
            self.table = table

        def query_gene(self, *, gene):
            return self.table.get(gene, [])

    good = Provider({"MYH7": [assertion("hypertrophic cardiomyopathy", "Definitive")],
                     "FBN1": [assertion("Marfan syndrome", "Definitive")],
                     "CFTR": [assertion("cystic fibrosis", "Definitive")]})
    assert probe_clingen_gene_validity(good)["status"] == "PASS"
    unreadable = Provider({"MYH7": [assertion("hypertrophic cardiomyopathy", None)]})
    assert "CLINGEN_VALIDITY_CLASSIFICATIONS_UNREADABLE" in probe_clingen_gene_validity(unreadable)["blockers"]


def test_clingen_erepo_export_layout(tmp_path):
    from backend.app.adapters.clingen.variant_pathogenicity import (
        ClinGenVariantPathogenicityProvider,
    )

    good = tmp_path / "erepo.tsv"
    good.write_text("Gene\tHGVS\tClassification\nMYH7\tNM_000257.4:c.1208G>A\tPathogenic\n")
    assert probe_clingen_variant_pathogenicity(ClinGenVariantPathogenicityProvider(resource_path=str(good)))["status"] == "PASS"
    renamed = tmp_path / "erepo2.tsv"
    renamed.write_text("Gene\tHGVS\tAssertion\nMYH7\tNM_000257.4:c.1208G>A\tPathogenic\n")
    probe = probe_clingen_variant_pathogenicity(ClinGenVariantPathogenicityProvider(resource_path=str(renamed)))
    assert probe["blockers"] == ["CLINGEN_EREPO_CLASSIFICATIONS_UNREADABLE"]


def _vep(outputs):
    class Provider:
        persistent_execution_service = None
        persistent_execution_required = False
        fasta = "/ref.fa"

        def annotate(self, variants, _context):
            return [outputs(v) for v in variants]
    return Provider()


def test_new_vep_release_with_the_established_answers_goes_to_the_director():
    from backend.app.domain.release_probe import VEP_KNOWN_ANSWERS, probe_vep_known_answers

    table = {(c, p): (g, e, f"ENSP0001:p.{prot}") for c, p, _r, _a, g, e, prot in VEP_KNOWN_ANSWERS}
    provider = _vep(lambda v: {"chr": v.chromosome, "pos": v.position, "gene_symbol": table[(v.chromosome, v.position)][0],
                               "effect": table[(v.chromosome, v.position)][1], "hgvsp": table[(v.chromosome, v.position)][2]})
    result = probe_vep_known_answers(provider)
    assert result["status"] == "REVIEW" and result["blockers"] == []


def test_new_vep_release_that_reads_differently_is_blocked():
    from backend.app.domain.release_probe import probe_vep_known_answers

    provider = _vep(lambda v: {"chr": v.chromosome, "pos": v.position, "gene_symbol": "HBB",
                               "effect": "synonymous_variant", "hgvsp": None})
    assert "VEP_KNOWN_ANSWER_WRONG" in probe_vep_known_answers(provider)["blockers"]


def test_vep_release_whose_output_cannot_be_read_is_blocked():
    from backend.app.domain.release_probe import probe_vep_known_answers

    class Broken:
        def annotate(self, *_):
            raise ValueError("unexpected JSON layout")
    assert probe_vep_known_answers(Broken())["blockers"] == ["VEP_KNOWN_ANSWER_RUN_FAILED"]
