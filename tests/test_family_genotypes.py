"""Family genotypes come from the joint-called VCF, as in a laboratory's trio analysis.

Regression for a workflow gap: parental genotypes were only available when a reviewer typed them in
for each variant, so de novo detection, compound-heterozygote phasing and parental origin did not
work on a real trio exome.
"""
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.app.domain.family_genotypes import SOURCE, import_family_genotypes, read_family_genotypes
from backend.app.domain.variant_identity import canonical_key, stable_variant_uuid

BCFTOOLS = shutil.which("bcftools")
needs_bcftools = pytest.mark.skipif(BCFTOOLS is None, reason="pinned bcftools not on PATH")

RECORDS = [  # pos, ref, alt, proband, mother, father
    (1000, "A", "G", "0/1", "0/0", "0/0"),   # de novo candidate
    (2000, "C", "T", "0/1", "0/1", "0/0"),   # maternal
    (3000, "G", "A", "0/1", "0/0", "0/1"),   # paternal
    (4000, "T", "TA", "1/1", "0/1", "0/1"),  # homozygous, both parents carriers
    (5000, "A", "C", "0|1", "0|0", "1|0"),   # phased
]


def _trio(tmp_path: Path) -> str:
    lines = ["##fileformat=VCFv4.2", "##contig=<ID=chr2,length=242193529>",
             '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">',
             '##FORMAT=<ID=DP,Number=1,Type=Integer,Description="Depth">',
             '##FORMAT=<ID=GQ,Number=1,Type=Integer,Description="Genotype quality">',
             '##FORMAT=<ID=AD,Number=R,Type=Integer,Description="Allele depths">',
             "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tHG002\tHG004\tHG003"]
    for pos, ref, alt, kid, mom, dad in RECORDS:
        lines.append(f"chr2\t{pos}\t.\t{ref}\t{alt}\t50\tPASS\t.\tGT:DP:GQ:AD\t{kid}:35:99:17,18\t{mom}:30:90:30,0\t{dad}:28:.:.")
    plain = tmp_path / "trio.vcf"
    plain.write_text("\n".join(lines) + "\n")
    out = str(tmp_path / "trio.vcf.gz")
    subprocess.run([BCFTOOLS, "view", "-Oz", "-o", out, str(plain)], check=True)
    return out


def _vid(pos, ref, alt):
    return stable_variant_uuid(canonical_key("GRCh38", "chr2", pos, ref, alt))


@needs_bcftools
def test_reads_each_relatives_call_with_depth_and_quality(tmp_path):
    calls = list(read_family_genotypes(BCFTOOLS, _trio(tmp_path), ["HG004", "HG003"], "GRCh38"))
    assert len(calls) == 10
    first_mother = next(c for c in calls if c.sample == "HG004" and c.variant_id == _vid(1000, "A", "G"))
    assert (first_mother.genotype, first_mother.depth, first_mother.genotype_quality, first_mother.allele_depths) == ("0/0", 30, 90, "30,0")
    first_father = next(c for c in calls if c.sample == "HG003" and c.variant_id == _vid(1000, "A", "G"))
    assert first_father.genotype_quality is None and first_father.allele_depths is None  # '.' is missing, not zero


@needs_bcftools
def test_import_records_parent_genotypes_and_drives_parental_origin(tmp_path, monkeypatch):
    from backend.app.application.triage import analysis_parental_origins
    from backend.app.config import settings
    from backend.app.infrastructure.db.base import Base
    from backend.app.infrastructure.db.models import (
        Analysis, Annotation, Artifact, Case, Organization, PedigreeMember, SegregationObservation, Specimen, User, Variant,
    )
    import backend.app.workflows.variant as workflow

    vcf = _trio(tmp_path)
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'f.db'}")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(settings, "bcftools_executable", BCFTOOLS)
    monkeypatch.setattr(workflow, "_materialize_artifact_for_worker", lambda db, artifact, temporary: Path(vcf))
    with Session(engine) as db:
        org = Organization(id=uuid4(), name="Lab")
        user = User(id=uuid4(), organization_id=org.id, display_name="Scientist", role="bioinformatician", status="ACTIVE")
        case = Case(id=uuid4(), organization_id=org.id, case_identifier="TRIO-1", status="ACTIVE", clinical_context={}, language="en",
                    created_by=user.id)
        analysis = Analysis(id=uuid4(), case_id=case.id, analysis_type="VARIANT_INTERPRETATION", workflow_id="variant-v1",
                            workflow_version="2.1", status="REQUIRES_REVIEW", reference_build="GRCh38", configuration={})
        db.add_all([org, user, case, analysis]); db.flush()
        db.add(Artifact(id=uuid4(), case_id=case.id, analysis_id=analysis.id, artifact_type="NORMALIZED_VCF", filename="n.vcf.gz",
                        media_type="application/gzip", size_bytes=1, sha256="a" * 64, storage_uri="file:///x", genome_build="GRCh38",
                        validation_status="VALID", created_at=datetime.now(UTC)))
        members = {}
        for sample, relation, proband, sex in (("HG002", None, True, "MALE"), ("HG004", "MOTHER", False, "FEMALE"), ("HG003", "FATHER", False, "MALE")):
            specimen = Specimen(id=uuid4(), case_id=case.id, specimen_identifier=f"S-{sample}", specimen_type="blood",
                                metadata_json={"vcf_sample_name": sample})
            db.add(specimen); db.flush()
            members[sample] = PedigreeMember(id=uuid4(), case_id=case.id, member_identifier=sample, relationship_to_proband=relation,
                                             sex=sex, affected_status="AFFECTED" if proband else "UNAFFECTED", is_proband=proband,
                                             sampled=True, specimen_id=specimen.id)
            db.add(members[sample])
        for pos, ref, alt, *_ in RECORDS:
            vid = _vid(pos, ref, alt)
            db.add(Variant(id=vid, genome_build="GRCh38", chromosome="2", position=pos, reference=ref, alternate=alt,
                           normalization_status="NORMALIZED", canonical_key=canonical_key("GRCh38", "chr2", pos, ref, alt), identifiers={}))
            db.add(Annotation(id=uuid4(), variant_id=vid, analysis_id=analysis.id, provider_name="VEP", provider_version="116",
                              resource_name="vep", resource_version="116", payload={}))
        db.flush()
        # A reviewer's hand-entered genotype for the father at the paternal site must survive.
        db.add(SegregationObservation(id=uuid4(), analysis_id=analysis.id, variant_id=_vid(3000, "G", "A"),
                                      pedigree_member_id=members["HG003"].id, genotype="0/1", source="HUMAN_REVIEW"))
        db.commit()

        result = import_family_genotypes(db, analysis.id, actor_id="user-1")
        assert result["samples"] == ["HG002", "HG003", "HG004"] and result["missing_samples"] == []
        assert result["observations"] == 14  # 5 variants x 3 samples, minus the reviewed one
        rows = db.scalars(select(SegregationObservation).where(SegregationObservation.source == SOURCE)).all()
        assert {r.zygosity for r in rows if r.variant_id == _vid(4000, "T", "TA") and r.pedigree_member_id == members["HG002"].id} == {"HOMOZYGOUS_ALTERNATE"}
        assert {r.phase for r in rows if r.variant_id == _vid(5000, "A", "C")} == {"PHASED"}

        origins = analysis_parental_origins(db, analysis.id)
        assert origins[str(_vid(1000, "A", "G"))] == "DE_NOVO_CANDIDATE"
        assert origins[str(_vid(2000, "C", "T"))] == "MATERNAL"
        assert origins[str(_vid(3000, "G", "A"))] == "PATERNAL"
        assert origins[str(_vid(4000, "T", "TA"))] == "AMBIGUOUS"

        # The relatives' genotypes can be linked as evidence for PS2/PM3/PP1; they are written once.
        from backend.app.infrastructure.db.models import Evidence
        written = {e.variant_id: e.statement for e in db.scalars(select(Evidence).where(Evidence.evidence_type == "SEGREGATION"))}
        assert "Mother 0/0 (DP 30, GQ 90)" in written[_vid(1000, "A", "G")]
        assert written[_vid(1000, "A", "G")].endswith("Not found in either parent.")
        assert written[_vid(2000, "C", "T")].endswith("Present in the mother, not in the father.")

        # Re-running is idempotent and still keeps the reviewer's entry.
        assert import_family_genotypes(db, analysis.id)["observations"] == 14
        assert db.scalars(select(SegregationObservation).where(SegregationObservation.source == "HUMAN_REVIEW")).one()
        assert len(db.scalars(select(Evidence).where(Evidence.evidence_type == "SEGREGATION")).all()) == len(written)


@needs_bcftools
def test_sample_identity_qc_runs_on_a_real_analysis_record(tmp_path, monkeypatch):
    """AWS trio run: the worker failed with "'Analysis' object has no attribute 'input_artifact_id'".

    The input VCF is recorded in Analysis.configuration; the QC must find it there.
    """
    from backend.app.config import settings
    from backend.app.domain.sample_identity_qc import TRIO_METRIC, run_for_analysis
    from backend.app.infrastructure.db.base import Base
    from backend.app.infrastructure.db.models import (
        Analysis, Artifact, Case, Organization, PedigreeMember, Specimen, TechnicalQCObservation, User,
    )
    import backend.app.workflows.variant as workflow

    vcf = _trio(tmp_path)
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'q.db'}")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(settings, "bcftools_executable", BCFTOOLS)
    monkeypatch.setattr(workflow, "_materialize_artifact_for_worker", lambda db, artifact, temporary: Path(vcf))
    with Session(engine) as db:
        org = Organization(id=uuid4(), name="Lab")
        user = User(id=uuid4(), organization_id=org.id, display_name="S", role="bioinformatician", status="ACTIVE")
        case = Case(id=uuid4(), organization_id=org.id, case_identifier="TRIO-2", status="ACTIVE", clinical_context={},
                    language="en", created_by=user.id)
        db.add_all([org, user, case]); db.flush()
        artifact = Artifact(id=uuid4(), case_id=case.id, artifact_type="VCF", filename="trio.vcf.gz",
                            media_type="application/gzip", size_bytes=1, sha256="b" * 64, storage_uri="file:///x",
                            genome_build="GRCh38", validation_status="VALID", created_at=datetime.now(UTC))
        db.add(artifact); db.flush()
        analysis = Analysis(id=uuid4(), case_id=case.id, analysis_type="VARIANT_INTERPRETATION", workflow_id="variant-v1",
                            workflow_version="2.1", status="REQUIRES_REVIEW", reference_build="GRCh38",
                            configuration={"input_artifact_id": str(artifact.id)})
        db.add(analysis)
        for sample, relation, proband, sex in (("HG002", None, True, "MALE"), ("HG004", "MOTHER", False, "FEMALE"),
                                               ("HG003", "FATHER", False, "MALE")):
            specimen = Specimen(id=uuid4(), case_id=case.id, specimen_identifier=f"S-{sample}", specimen_type="blood",
                                metadata_json={"vcf_sample_name": sample})
            db.add(specimen); db.flush()
            db.add(PedigreeMember(id=uuid4(), case_id=case.id, member_identifier=sample, relationship_to_proband=relation,
                                  sex=sex, affected_status="AFFECTED" if proband else "UNAFFECTED", is_proband=proband,
                                  sampled=True, specimen_id=specimen.id))
        db.commit()
        result = run_for_analysis(db, analysis.id, max_trio_error_rate=0.5)
        assert result["trio_check"] is not None
        assert db.scalars(select(TechnicalQCObservation).where(TechnicalQCObservation.metric_name == TRIO_METRIC)).one()


def test_an_allele_listed_twice_in_a_merged_family_file_gives_one_call_the_informative_one():
    """Northside customer walk: a merged DRAGEN trio repeats chr20:32964023 C>T; the import stopped with a database error."""
    from backend.app.domain.family_genotypes import SampleGenotype, one_call_per_allele

    vid = _vid(1000, "A", "G")
    at = ("chr2", "1000")
    calls = [SampleGenotype(vid, "dad", "./.", None, None, None, at), SampleGenotype(vid, "mom", "0/.", 27, 39, None, at),
             SampleGenotype(vid, "dad", "0/1", 33, 39, "21,12", at), SampleGenotype(vid, "mom", "./.", None, None, None, at),
             SampleGenotype(_vid(2000, "C", "T"), "dad", "0/0", 30, 50, "30,0", ("chr2", "2000"))]
    result = [(c.sample, c.genotype, repeated) for c, repeated in one_call_per_allele(calls)]
    assert result == [("dad", "0/1", ["./.", "0/1"]), ("mom", "0/.", ["0/.", "./."]), ("dad", "0/0", [])]


def test_the_patients_genotype_in_the_second_record_of_an_allele_is_not_hidden_by_the_first():
    from backend.app.domain.sample_call import combine_repeated_records
    from backend.app.domain.schemas import CanonicalVariant

    def record(alt, genotype, dosage, position=10):
        return CanonicalVariant(genome_build="GRCh38", chromosome="20", position=position, reference="C", alternate=alt,
                                sample_call={"source_genotype": genotype, "genotype": genotype, "selected_alt_dosage": dosage})

    out = list(combine_repeated_records([record("T", "./.", 0), record("G", "0/1", 1), record("T", "0/1", 1), record("T", "0/0", 0, 11)]))
    assert [v.sample_call["genotype"] for v in out] == ["0/1", "0/1", "0/1", "0/0"]
    assert out[0].sample_call["repeated_record_genotypes"] == ["./.", "0/1"]
    assert "repeated_record_genotypes" not in out[1].sample_call and "repeated_record_genotypes" not in out[3].sample_call


@needs_bcftools
@pytest.mark.parametrize("options, merged", [("", True), ("-0 ", True), ("-g ref.fa ", False), (None, False)])
def test_a_merged_family_file_is_recognised(tmp_path, options, merged):
    from backend.app.domain.family_genotypes import is_merged_file

    text = subprocess.run([BCFTOOLS, "view", _trio(tmp_path)], capture_output=True, text=True, check=True).stdout
    if options is not None:
        text = text.replace("#CHROM", f"##bcftools_mergeCommand=merge {options}-Oz -o f.vcf.gz a.vcf.gz b.vcf.gz; Date=Mon\n#CHROM", 1)
    path = tmp_path / "family.vcf"
    path.write_text(text)
    assert is_merged_file(BCFTOOLS, str(path)) is merged


def test_only_a_reference_call_without_any_data_counts_as_filled_in():
    from backend.app.domain.family_genotypes import SampleGenotype, _filled_in

    def call(gt, dp=None, gq=None, ad=None):
        return SampleGenotype(uuid4(), "MOTHER", gt, dp, gq, ad)

    assert _filled_in(call("0/0")) and _filled_in(call("0|0"))
    assert not _filled_in(call("0/0", dp=30)) and not _filled_in(call("0/1")) and not _filled_in(call("./."))


@needs_bcftools
def test_no_de_novo_candidate_from_a_merged_file(tmp_path, monkeypatch):
    """``bcftools merge -0`` writes 0/0 for a parent nobody looked at: the variant must not look de novo."""
    from backend.app.application.triage import analysis_parental_origins
    from backend.app.config import settings
    from backend.app.domain.family_genotypes import family_import_state
    from backend.app.infrastructure.db.base import Base
    from backend.app.infrastructure.db.models import (
        Analysis, Artifact, Case, Organization, PedigreeMember, SegregationObservation, Specimen, User, Variant,
    )
    import backend.app.workflows.variant as workflow

    files = []
    for sample, records in (("KID", [(1000, "A", "G"), (2000, "C", "T")]), ("MOM", [(2000, "C", "T")]), ("DAD", [(9000, "C", "T")])):
        plain = tmp_path / f"{sample}.vcf"
        plain.write_text("\n".join([
            "##fileformat=VCFv4.2", "##contig=<ID=chr2,length=242193529>",
            '##FORMAT=<ID=GT,Number=1,Type=String,Description="g">', '##FORMAT=<ID=DP,Number=1,Type=Integer,Description="d">',
            f"#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\t{sample}",
            *[f"chr2\t{p}\t.\t{r}\t{a}\t50\tPASS\t.\tGT:DP\t0/1:30" for p, r, a in records]]) + "\n")
        subprocess.run([BCFTOOLS, "view", "-Oz", "-W", "-o", f"{plain}.gz", str(plain)], check=True)
        files.append(f"{plain}.gz")
    vcf = tmp_path / "family.vcf.gz"
    subprocess.run([BCFTOOLS, "merge", "-0", "-Oz", "-o", str(vcf), *files], check=True)

    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'm.db'}")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(settings, "bcftools_executable", BCFTOOLS)
    monkeypatch.setattr(workflow, "_materialize_artifact_for_worker", lambda db, artifact, temporary: vcf)
    with Session(engine) as db:
        org = Organization(id=uuid4(), name="Lab")
        user = User(id=uuid4(), organization_id=org.id, display_name="S", role="bioinformatician", status="ACTIVE")
        case = Case(id=uuid4(), organization_id=org.id, case_identifier="M-1", status="ACTIVE", clinical_context={}, language="en", created_by=user.id)
        analysis = Analysis(id=uuid4(), case_id=case.id, analysis_type="VARIANT_INTERPRETATION", workflow_id="variant-v1",
                            workflow_version="2.1", status="REQUIRES_REVIEW", reference_build="GRCh38", configuration={})
        db.add_all([org, user, case, analysis]); db.flush()
        db.add(Artifact(id=uuid4(), case_id=case.id, analysis_id=analysis.id, artifact_type="NORMALIZED_VCF", filename="n.vcf.gz",
                        media_type="application/gzip", size_bytes=1, sha256="a" * 64, storage_uri="file:///x", genome_build="GRCh38",
                        validation_status="VALID", created_at=datetime.now(UTC)))
        for sample, relation in (("KID", None), ("MOM", "MOTHER"), ("DAD", "FATHER")):
            specimen = Specimen(id=uuid4(), case_id=case.id, specimen_identifier=sample, specimen_type="blood", metadata_json={"vcf_sample_name": sample})
            db.add(specimen); db.flush()
            db.add(PedigreeMember(id=uuid4(), case_id=case.id, member_identifier=sample, relationship_to_proband=relation, sex="UNKNOWN",
                                  affected_status="UNKNOWN", is_proband=relation is None, sampled=True, specimen_id=specimen.id))
        for pos, ref, alt in ((1000, "A", "G"), (2000, "C", "T"), (9000, "C", "T")):
            db.add(Variant(id=_vid(pos, ref, alt), genome_build="GRCh38", chromosome="2", position=pos, reference=ref, alternate=alt,
                           normalization_status="NORMALIZED", canonical_key=canonical_key("GRCh38", "chr2", pos, ref, alt), identifiers={}))
        db.commit()
        result = import_family_genotypes(db, analysis.id)
        assert result["merged_file"] is True and result["not_examined"] == 4
        origins = analysis_parental_origins(db, analysis.id)
        assert origins[str(_vid(1000, "A", "G"))] == "UNKNOWN"
        assert origins[str(_vid(2000, "C", "T"))] == "MATERNAL_ONE_PARENT_TESTED"
        kept = db.scalars(select(SegregationObservation).where(SegregationObservation.variant_id == _vid(1000, "A", "G"))).all()
        assert sorted(o.genotype for o in kept) == ["./.", "./.", "0/1"]
        assert [o.metadata_json.get("genotype_in_file") for o in kept if o.genotype == "./."] == ["0/0", "0/0"]
        assert family_import_state(db, analysis.id)["merged_file"] is True


@pytest.mark.parametrize("separated, in_file, stored", [
    ("0/.", "0/2", "0/0"), ("./.", "2/3", "0/0"), ("1/.", "1/2", "1/0"), (".|1", "2|1", "0|1"),      # read completely: another allele is not this one
    ("0/.", "./0", "./."), ("0/.", "0/.", "./."), ("./1", "./1", "./1"), ("./.", "./2", "./."),       # one copy was not read
    ("0/.", ".", "0/."), ("0/1", "0/1", "0/1"), ("0", "0", "0"), (".", "2", "0")])
def test_a_point_in_a_separated_record_is_read_with_the_genotype_of_the_file(separated, in_file, stored):
    """GLnexus and DRAGEN write ./0 where one copy of a parent was not read: the variant was then shown as new in the child."""
    from backend.app.domain.family_genotypes import for_this_allele

    assert for_this_allele(separated, in_file) == stored
