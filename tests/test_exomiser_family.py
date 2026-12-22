"""A family VCF reaches Exomiser with a pedigree that names exactly the people in it; a single patient is unchanged."""
import shutil
import subprocess
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.application.exomiser_family import exomiser_input
from backend.app.domain.family_genotypes import vcf_samples
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Case, Organization, PedigreeMember, PedigreeRelationship, Specimen, User

BCFTOOLS = shutil.which("bcftools")
pytestmark = pytest.mark.skipif(BCFTOOLS is None, reason="pinned bcftools not on PATH")


def vcf(tmp_path, samples, records):
    lines = ["##fileformat=VCFv4.2", "##contig=<ID=chr2>", '##FORMAT=<ID=GT,Number=1,Type=String,Description="GT">',
             "\t".join(["#CHROM", "POS", "ID", "REF", "ALT", "QUAL", "FILTER", "INFO", "FORMAT", *samples])]
    lines += ["\t".join(["chr2", str(pos), ".", "A", "G", "50", "PASS", ".", "GT", *calls]) for pos, calls in records]
    path = tmp_path / "in.vcf"
    path.write_text("\n".join(lines) + "\n")
    return path


@pytest.fixture
def lab():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        org = Organization(id=uuid4(), name="Lab")
        user = User(id=uuid4(), organization_id=org.id, display_name="S", role="bioinformatician", status="ACTIVE")
        case = Case(id=uuid4(), organization_id=org.id, case_identifier="T", status="ACTIVE", clinical_context={}, language="en",
                    created_by=user.id)
        db.add_all([org, user, case])
        db.flush()

        def person(sample, relation, sex, status, proband=False):
            specimen = Specimen(id=uuid4(), case_id=case.id, specimen_identifier=f"S-{sample}", specimen_type="blood",
                                metadata_json={"vcf_sample_name": sample})
            db.add(specimen)
            db.flush()
            row = PedigreeMember(id=uuid4(), case_id=case.id, member_identifier=f"M-{sample}", relationship_to_proband=relation, sex=sex,
                                 affected_status=status, is_proband=proband, specimen_id=specimen.id)
            db.add(row)
            db.flush()
            return row
        yield db, case, person


TRIO = [(10, ("0/1", "0/0", "0/1")), (20, ("0/1", "0/1", "0/0")), (30, ("0/1", "0/1", "0/0"))]


def test_one_sample_is_given_unchanged(lab, tmp_path):
    db, case, _ = lab
    path = vcf(tmp_path, ["KID"], [(10, ("0/1",))])
    assert exomiser_input(db, case.id, path, "KID", tmp_path, BCFTOOLS) == (path, None)


def test_family_gets_the_patients_variants_and_a_matching_pedigree(lab, tmp_path):
    db, case, person = lab
    person("KID", "PROBAND", "MALE", "UNKNOWN", proband=True)
    mother = person("MOM", "MOTHER", "FEMALE", "UNAFFECTED")
    sister = person("SIS", "SISTER", "FEMALE", "AFFECTED")
    person("NOT_IN_VCF", "FATHER", "MALE", "UNAFFECTED")
    db.add(PedigreeRelationship(id=uuid4(), case_id=case.id, parent_member_id=mother.id, child_member_id=sister.id))
    db.flush()
    path = vcf(tmp_path, ["MOM", "STRANGER", "KID", "SIS"],
               [(10, ("0/1", "0/1", "0/0", "0/0")), (20, ("0/1", "0/0", "0/1", "0/1")), (30, ("0/0", "0/0", "1/1", "0/0"))])
    out, ped = exomiser_input(db, case.id, path, "KID", tmp_path, BCFTOOLS)
    assert vcf_samples(BCFTOOLS, str(out)) == ["KID", "MOM", "SIS"]
    kept = subprocess.run([BCFTOOLS, "query", "-f", "%POS\n", str(out)], capture_output=True, text=True, check=True).stdout.split()
    assert kept == ["20", "30"]  # the patient does not carry position 10
    rows = {f[1]: f[2:] for f in (line.split("\t") for line in ped.read_text().splitlines())}
    assert rows == {"KID": ["0", "MOM", "1", "2"], "MOM": ["0", "0", "2", "1"], "SIS": ["0", "MOM", "2", "2"]}


def test_family_vcf_without_a_pedigree_is_the_patient_alone(lab, tmp_path):
    db, case, _ = lab
    out, ped = exomiser_input(db, case.id, vcf(tmp_path, ["MOM", "KID", "DAD"], TRIO), "KID", tmp_path, BCFTOOLS)
    assert ped is None and vcf_samples(BCFTOOLS, str(out)) == ["KID"]
