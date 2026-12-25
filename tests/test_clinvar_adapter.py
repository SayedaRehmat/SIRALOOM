import gzip
from pathlib import Path
from uuid import uuid4

from backend.app.adapters.evidence.clinvar import ClinVarProviderError, ClinVarVCVProvider
from backend.app.domain.resource_execution import ResolvedResourceExecution
from backend.app.domain.resource_source_contract import ResourceExecutionContract


def _resolved(path: Path) -> ResolvedResourceExecution:
    resource_id = uuid4()
    qualification_id = uuid4()
    contract = ResourceExecutionContract(
        provider_id="NCBI ClinVar",
        provider_version="release-xml-v1",
        access_method="LOCAL_ONLY",
        endpoint=None,
        location=str(path),
        dataset="ClinVar VCV XML",
    )
    return ResolvedResourceExecution(
        resource_id=resource_id,
        resource_version="2026-09",
        qualification_id=qualification_id,
        qualification_version="siraloom-resource-qualification-v1",
        contract=contract,
        contract_hash="a" * 64,
    )


def _write_fixture(tmp_path: Path) -> Path:
    path = tmp_path / "ClinVarVCVRelease_2026-09.xml.gz"
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<ClinVarVariationRelease ReleaseDate="2026-09-03">
  <VariationArchive Accession="VCV000000001" Version="3" VariationID="12345">
    <ClassifiedRecord>
      <SimpleAllele ID="67890" VariationID="12345">
        <Location>
          <SequenceLocation Assembly="GRCh38" Chr="1" Accession="NC_000001.11"
              start="100" stop="100" positionVCF="100"
              referenceAllele="A" alternateAllele="G" />
        </Location>
      </SimpleAllele>
      <RCVList>
        <RCVAccession Accession="RCV000000001" Version="2" />
        <RCVAccession Accession="RCV000000002" Version="7" />
      </RCVList>
      <ClinicalAssertionList>
        <ClinicalAssertion>
          <ClinVarAccession Accession="SCV000000001" Version="4" />
          <Classification>
            <GermlineClassification>
              <Description>Pathogenic</Description>
              <ReviewStatus>criteria provided, single submitter</ReviewStatus>
            </GermlineClassification>
          </Classification>
          <AttributeSet>
            <Attribute Type="AssertionMethod">Example criteria</Attribute>
          </AttributeSet>
          <ObservedIn>
            <Condition>
              <Name>Example disease</Name>
            </Condition>
          </ObservedIn>
        </ClinicalAssertion>
        <ClinicalAssertion>
          <ClinVarAccession Accession="SCV000000002" Version="1" />
          <Classification>
            <GermlineClassification>
              <Description>Benign</Description>
              <ReviewStatus>criteria provided, single submitter</ReviewStatus>
            </GermlineClassification>
          </Classification>
          <ObservedIn>
            <Condition>
              <Name>Example disease</Name>
            </Condition>
          </ObservedIn>
        </ClinicalAssertion>
      </ClinicalAssertionList>
    </ClassifiedRecord>
  </VariationArchive>
</ClinVarVariationRelease>
"""
    with gzip.open(path, "wb") as handle:
        handle.write(xml.encode())
    return path


def test_clinvar_queries_all_submitted_assertions_and_release_identity(tmp_path):
    path = _write_fixture(tmp_path)
    provider = ClinVarVCVProvider.from_execution_contract(
        resolved=_resolved(path),
        resource_location=str(path),
        genome_build="GRCh38",
        index_root=str(path.parent / "cache"),
    )

    records = provider.query_variant(
        chromosome="chr1",
        position=100,
        reference="a",
        alternate="g",
    )

    assert {record.record_type for record in records} == {"SCV", "VCV"}
    assert {(r.record_type, r.accession, r.version) for r in records} == {
        ("VCV", "VCV000000001", "3"),
        ("SCV", "SCV000000001", "4"),
        ("SCV", "SCV000000002", "1"),
    }
    assert records[0].payload["vcv"] == {
        "accession": "VCV000000001",
        "version": "3",
        "variation_id": "12345",
    }
    assert records[0].rcv_accessions == (
        "RCV000000001.2",
        "RCV000000002.7",
    )
    assert {r.classification for r in records if r.record_type == "SCV"} == {"Pathogenic", "Benign"}
    vcv = next(r for r in records if r.record_type == "VCV")
    assert vcv.rcv_accessions == ("RCV000000001.2", "RCV000000002.7")
    assert vcv.payload["vcv"]["accession"] == "VCV000000001"


def test_clinvar_index_is_invalidated_when_authoritative_release_changes(tmp_path):
    path = _write_fixture(tmp_path)
    provider = ClinVarVCVProvider.from_execution_contract(
        resolved=_resolved(path),
        resource_location=str(path),
        genome_build="GRCh38",
        index_root=str(path.parent / "cache"),
    )
    assert len(provider.query_variant(
        chromosome="1", position=100, reference="A", alternate="G"
    )) == 3
    initial_sha256 = provider.source_sha256

    with gzip.open(path, "wb") as handle:
        handle.write(
            b'<ClinVarVariationRelease><VariationArchive Accession="VCV000000009" '
            b'Version="1" VariationID="9"><ClassifiedRecord>'
            b'<SimpleAllele><Location><SequenceLocation Assembly="GRCh38" Chr="1" '
            b'start="200" stop="200" referenceAllele="C" alternateAllele="T"/>'
            b'</Location></SimpleAllele></ClassifiedRecord></VariationArchive>'
            b'</ClinVarVariationRelease>'
        )

    assert provider.query_variant(
        chromosome="1", position=100, reference="A", alternate="G"
    ) == []
    assert provider.source_sha256 != initial_sha256
    assert len(provider.query_variant(
        chromosome="1", position=200, reference="C", alternate="T"
    )) == 1


def test_clinvar_rejects_non_local_execution_contract(tmp_path):
    path = _write_fixture(tmp_path)
    resolved = _resolved(path)
    remote = ResourceExecutionContract(
        provider_id="NCBI ClinVar",
        provider_version="release-xml-v1",
        access_method="HTTPS",
        endpoint="https://example.invalid/clinvar.xml.gz",
        location=None,
        dataset="ClinVar VCV XML",
    )
    resolved = ResolvedResourceExecution(
        resource_id=resolved.resource_id,
        resource_version=resolved.resource_version,
        qualification_id=resolved.qualification_id,
        qualification_version=resolved.qualification_version,
        contract=remote,
        contract_hash=resolved.contract_hash,
    )
    try:
        ClinVarVCVProvider.from_execution_contract(
            resolved=resolved,
            resource_location=str(path),
            genome_build="GRCh38",
            index_root=str(path.parent / "cache"),
        )
    except ClinVarProviderError as exc:
        assert "local XML file" in str(exc)
    else:
        raise AssertionError("remote ClinVar execution contract must be rejected")


def test_clinvar_rejects_location_mismatch(tmp_path):
    path = _write_fixture(tmp_path)
    other = tmp_path / "ClinVarVCVRelease_2026-09-other.xml.gz"
    other.write_bytes(path.read_bytes())
    try:
        ClinVarVCVProvider.from_execution_contract(
            resolved=_resolved(path),
            resource_location=str(other),
            genome_build="GRCh38",
            index_root=str(path.parent / "cache"),
        )
    except ClinVarProviderError as exc:
        assert "location" in str(exc).lower()
    else:
        raise AssertionError("location mismatch must be rejected")


def test_clinvar_release_is_hashed_once_for_many_queries(tmp_path, monkeypatch):
    """Live lab: every variant query re-hashed the 6.1 GB release, so one exome's evidence step
    ran for hours at 230 MB/s of disk reads. The digest is re-read only if the file changes."""
    import backend.app.adapters.evidence.clinvar as clinvar_module

    path = _write_fixture(tmp_path)
    provider = ClinVarVCVProvider.from_execution_contract(
        resolved=_resolved(path), resource_location=str(path), genome_build="GRCh38",
        index_root=str(path.parent / "cache"),
    )
    calls = {"n": 0}
    real = clinvar_module._sha256_file

    def counting(target):
        if Path(target) == path:
            calls["n"] += 1
        return real(target)

    monkeypatch.setattr(clinvar_module, "_sha256_file", counting)
    for _ in range(50):
        provider.query_variant(chromosome="1", position=100, reference="A", alternate="G")
    assert calls["n"] == 0


def test_clinvar_indexes_duplications_that_carry_only_vcf_location_attributes(tmp_path):
    """Real ClinVar XML gives insertions/duplications no referenceAllele/alternateAllele.

    Shape taken from VCV000089418 (MSH6 c.3557-4dup, expert panel Benign) in the
    2026-12 release: the gene-level location has no alleles, the variant location
    has only positionVCF/referenceAlleleVCF/alternateAlleleVCF.
    """
    path = tmp_path / "ClinVarVCVRelease_2026-12.xml.gz"
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<ClinVarVariationRelease ReleaseDate="2026-12-01">
  <VariationArchive VariationID="89418" VariationName="NM_000179.3(MSH6):c.3557-4dup" Accession="VCV000089418" Version="29">
    <ClassifiedRecord>
      <SimpleAllele AlleleID="95124" VariationID="89418">
        <GeneList><Gene Symbol="MSH6">
          <Location><SequenceLocation Assembly="GRCh38" Chr="2" start="47783145" stop="47810101" Strand="+"/></Location>
        </Gene></GeneList>
        <Location>
          <SequenceLocation Assembly="GRCh38" Chr="2" Accession="NC_000002.12" start="47805601" stop="47805602"
              variantLength="1" positionVCF="47805601" referenceAlleleVCF="A" alternateAlleleVCF="AT"/>
          <SequenceLocation Assembly="GRCh38" Chr="2" start="47805601" stop="47805602"
              positionVCF="47805601" referenceAlleleVCF="A" alternateAlleleVCF="AT"/>
        </Location>
      </SimpleAllele>
      <RCVList><RCVAccession Accession="RCV000075311" Version="9"/></RCVList>
      <Classifications>
        <GermlineClassification>
          <ReviewStatus>reviewed by expert panel</ReviewStatus>
          <Description>Benign</Description>
        </GermlineClassification>
      </Classifications>
    </ClassifiedRecord>
  </VariationArchive>
</ClinVarVariationRelease>
"""
    with gzip.open(path, "wb") as handle:
        handle.write(xml.encode())
    provider = ClinVarVCVProvider.from_execution_contract(
        resolved=_resolved(path),
        resource_location=str(path),
        genome_build="GRCh38",
        index_root=str(tmp_path / "cache"),
    )

    records = provider.query_variant(chromosome="chr2", position=47805601, reference="A", alternate="AT")

    vcv = [record for record in records if record.record_type == "VCV"]
    assert [(r.accession, r.version) for r in vcv] == [("VCV000089418", "29")]
    assert vcv[0].classification == "Benign"
    assert vcv[0].review_status == "reviewed by expert panel"
    # The gene-level location (no alleles) must not create a record.
    assert provider.query_variant(chromosome="2", position=47783145, reference="A", alternate="AT") == []


def test_submitted_records_use_the_real_release_layout(tmp_path):
    """Layout copied from ClinVarVCVRelease_2026-12 (SCV000020633): class and review status sit directly under
    <Classification>, the submitter is an attribute of <ClinVarAccession>, the condition is an ElementValue.
    The earlier fixture used the aggregate record's layout for submissions, so every SCV class read as empty."""
    path = tmp_path / "ClinVarVCVRelease_2026-12.xml.gz"
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<ClinVarVariationRelease ReleaseDate="2026-12-01">
  <VariationArchive Accession="VCV000000025" Version="5" VariationID="25">
    <ClassifiedRecord>
      <SimpleAllele VariationID="25">
        <Location>
          <SequenceLocation Assembly="GRCh38" Chr="3" start="98593745" stop="98593745" positionVCF="98593745"
              referenceAlleleVCF="C" alternateAlleleVCF="T" referenceAllele="C" alternateAllele="T"/>
        </Location>
      </SimpleAllele>
      <RCVList><RCVAccession Accession="RCV000000025" Version="3"/></RCVList>
      <Classifications>
        <GermlineClassification>
          <ReviewStatus>reviewed by expert panel</ReviewStatus>
          <Description>Pathogenic</Description>
        </GermlineClassification>
      </Classifications>
      <ClinicalAssertionList>
        <ClinicalAssertion ID="20633" ContributesToAggregateClassification="true">
          <ClinVarAccession Accession="SCV000020633" Type="SCV" Version="4" SubmitterName="Example Expert Panel" OrgID="3"/>
          <RecordStatus>current</RecordStatus>
          <Classification DateLastEvaluated="1997-01-01">
            <ReviewStatus>reviewed by expert panel</ReviewStatus>
            <GermlineClassification>Pathogenic</GermlineClassification>
          </Classification>
          <Assertion>variation to disease</Assertion>
          <TraitSet Type="Disease">
            <Trait Type="Disease">
              <Name><ElementValue Type="Preferred">COPROPORPHYRIA</ElementValue></Name>
            </Trait>
          </TraitSet>
        </ClinicalAssertion>
      </ClinicalAssertionList>
    </ClassifiedRecord>
  </VariationArchive>
</ClinVarVariationRelease>
"""
    with gzip.open(path, "wb") as handle:
        handle.write(xml.encode())
    provider = ClinVarVCVProvider.from_execution_contract(
        resolved=_resolved(path), resource_location=str(path), genome_build="GRCh38",
        index_root=str(tmp_path / "cache"))
    records = {r.record_type: r for r in provider.query_variant(chromosome="3", position=98593745, reference="C", alternate="T")}
    scv = records["SCV"]
    assert scv.payload["classification"] == "Pathogenic"
    assert scv.payload["review_status"] == "reviewed by expert panel"
    assert scv.payload["submitter"] == "Example Expert Panel"
    assert scv.payload["condition"] == "COPROPORPHYRIA"
    assert records["VCV"].payload["classification"] == "Pathogenic"


def test_rebuild_removes_the_outdated_index_first(tmp_path, monkeypatch):
    from backend.app.adapters.evidence import clinvar

    path = _write_fixture(tmp_path)
    provider = ClinVarVCVProvider.from_execution_contract(
        resolved=_resolved(path), resource_location=str(path), genome_build="GRCh38", index_root=str(tmp_path / "cache"))
    provider.query_variant(chromosome="1", position=100, reference="A", alternate="G")
    index = provider.index_path
    seen = []
    original = clinvar.sqlite3.connect

    def spy(target, *a, **k):
        if str(target).endswith(".tmp"):
            seen.append(index.exists())
        return original(target, *a, **k)

    monkeypatch.setattr(clinvar, "CLINVAR_INDEX_SCHEMA_VERSION", "older-test")
    monkeypatch.setattr(clinvar.sqlite3, "connect", spy)
    clinvar._build_index_unlocked(xml_path=path, index_path=index, source_sha256="x", resource_version="2026-09", genome_build="GRCh38")
    assert seen and seen[0] is False  # the old index was gone before the new one was written
    assert index.exists()


def test_a_waiting_builder_finds_the_index_built_and_does_not_rebuild(tmp_path, monkeypatch):
    from backend.app.adapters.evidence import clinvar

    path = _write_fixture(tmp_path)
    index = tmp_path / "cache" / "index.sqlite3"
    index.parent.mkdir()
    (index.parent / ".index.sqlite3.dead.tmp").write_text("a builder that was stopped")
    clinvar._build_index(xml_path=path, index_path=index, source_sha256="s", resource_version="2026-09", genome_build="GRCh38")
    assert not list(index.parent.glob("*.tmp"))
    calls = []
    monkeypatch.setattr(clinvar, "_build_index_unlocked", lambda **kw: calls.append(kw))
    clinvar._build_index(xml_path=path, index_path=index, source_sha256="s", resource_version="2026-09", genome_build="GRCh38")
    assert calls == []


def _archive(accession, variation, alleles, review, description, hgvs=""):
    places = "".join(
        f'<SimpleAllele VariationID="{n}"><Location><SequenceLocation Assembly="GRCh38" Chr="{c}" Accession="x" start="{p}" stop="{p}" '
        f'positionVCF="{p}" referenceAlleleVCF="{r}" alternateAlleleVCF="{a}" /></Location>{hgvs}</SimpleAllele>'
        for n, (c, p, r, a) in enumerate(alleles, 1))
    body = places if len(alleles) == 1 else f"<Haplotype>{places}</Haplotype>"
    return (f'<VariationArchive Accession="{accession}" Version="1" VariationID="{variation}"><ClassifiedRecord>{body}'
            f"<Classifications><GermlineClassification><ReviewStatus>{review}</ReviewStatus><Description>{description}</Description>"
            f"</GermlineClassification></Classifications></ClassifiedRecord></VariationArchive>")


def test_the_class_of_a_combination_is_never_read_as_the_class_of_one_variant(tmp_path):
    """CFTR TG[13] alone is benign, together with T[5] pathogenic: found when comparing a genome with NCBI's own file."""
    from types import SimpleNamespace

    from backend.app.evidence.engine import EvidenceEngine
    from backend.app.reporting.variant_report import clinvar_by_variant, is_known_pathogenic

    protein = ('<HGVSlist><HGVS><NucleotideExpression sequenceAccession="NM_1" /><ProteinExpression change="p.Arg5Cys" /></HGVS></HGVSlist>')
    alone, other = ("7", 117548606, "A", "ATG"), ("7", 117548628, "GTT", "G")
    several, single = "criteria provided, multiple submitters, no conflicts", "criteria provided, single submitter"
    path = tmp_path / "ClinVarVCVRelease_2026-09.xml.gz"
    with gzip.open(path, "wb") as handle:
        handle.write(('<?xml version="1.0"?><ClinVarVariationRelease>'
                      + _archive("VCV000229652", 1, [alone], several, "Benign")
                      + _archive("VCV000818121", 2, [alone, other], single, "Pathogenic", protein)
                      + _archive("VCV000000009", 3, [("X", 300000, "C", "T"), ("Y", 300000, "C", "T")], single, "Pathogenic")
                      + "</ClinVarVariationRelease>").encode())
    provider = ClinVarVCVProvider.from_execution_contract(
        resolved=_resolved(path),
        resource_location=str(path),
        genome_build="GRCh38",
        index_root=str(path.parent / "cache"),
    )
    found = provider.query_variant(chromosome="7", position=117548606, reference="A", alternate="ATG")
    assert {a.accession: bool(a.payload.get("combination")) for a in found} == {"VCV000229652": False, "VCV000818121": True}
    on_x = provider.query_variant(chromosome="X", position=300000, reference="C", alternate="T")
    assert [bool(a.payload.get("combination")) for a in on_x] == [False]     # one variant, listed on X and on Y
    assert provider.query_residue(transcript="NM_1", protein_position=5) == []

    records = EvidenceEngine().build_from_clinvar_assertions(
        variant_id=uuid4(), assertions=found, resource_id=uuid4(), resource_name="ClinVar", resource_version="1",
        request_fingerprint="f", execution_metadata={})
    combined = next(r for r in records if "VCV000818121" in r.statement)
    assert combined.direction == "NEUTRAL" and "not for this variant alone" in combined.statement

    def table(order):
        rows = [("v", r.payload) for r in order]
        return clinvar_by_variant(SimpleNamespace(execute=lambda _q: rows), uuid4(), None)["v"][0]
    assert table(records) == table(records[::-1]) == "Benign"
    only = table([combined])
    assert only == "Only together with another variant: Pathogenic" and not is_known_pathogenic(only)


def _release(tmp_path, body, name="r.xml.gz"):
    path = tmp_path / name
    path.write_bytes(gzip.compress(('<?xml version="1.0" encoding="UTF-8"?>\n<ClinVarVariationRelease xmlns:xsi="x" ReleaseDate="2026">\n'
                                    + body + "\n</ClinVarVariationRelease>\n").encode()))
    return path


def _content(path):
    import sqlite3

    with sqlite3.connect(path) as db:
        return (db.execute("SELECT * FROM clinvar_records ORDER BY id").fetchall(),
                db.execute("SELECT value FROM metadata WHERE key='xml_elements'").fetchone())


def test_a_release_read_in_pieces_and_by_several_processes_gives_the_same_index(tmp_path, monkeypatch):
    from backend.app.adapters.evidence import clinvar

    body = "\n".join(_archive(f"VCV{n:09d}", n, [("1", n, "A", "G")], "criteria provided, single submitter", "Pathogenic &amp; é")
                     for n in range(1, 300))
    path = _release(tmp_path, body)
    real, contents = clinvar._archive_batches, []
    for size, alone in ((1 << 24, 1 << 30), (700, 1 << 30), (5000, 0)):
        monkeypatch.setattr(clinvar, "_archive_batches", lambda handle, size=size: real(handle, size))
        monkeypatch.setattr(clinvar, "_ALONE_BELOW_BYTES", alone)
        index = tmp_path / f"{size}.sqlite3"
        clinvar._build_index(xml_path=path, index_path=index, source_sha256="s", resource_version="v", genome_build="GRCh38")
        contents.append(_content(index)[0])
    assert len(contents[0]) == 299 and contents[0] == contents[1] == contents[2]


def test_damage_anywhere_in_the_release_is_found(tmp_path, monkeypatch):
    import pytest

    from backend.app.adapters.evidence import clinvar

    good = [_archive(f"VCV{n:09d}", n, [("1", n, "A", "G")], "x", "Benign") for n in range(1, 60)]
    real = clinvar._archive_batches
    monkeypatch.setattr(clinvar, "_archive_batches", lambda handle: real(handle, 900))
    broken = {
        "inside": [*good[:30], good[30].replace("</ClassifiedRecord>", ""), *good[31:]],
        "between": [*good[:30], "<Loose>", *good[30:]],
        "last record cut": [*good[:-1], good[-1][:-20]],
    }
    for name, records in broken.items():
        path = _release(tmp_path, "\n".join(records), f"{name}.xml.gz")
        with pytest.raises(ClinVarProviderError):
            clinvar._build_index(xml_path=path, index_path=tmp_path / name / "i.sqlite3", source_sha256="s",
                                 resource_version="v", genome_build="GRCh38")
    whole = _release(tmp_path, "\n".join(good)).read_bytes()
    (tmp_path / "cut.xml.gz").write_bytes(whole[:-40])
    with pytest.raises(ClinVarProviderError):
        clinvar._build_index(xml_path=tmp_path / "cut.xml.gz", index_path=tmp_path / "cut" / "i.sqlite3", source_sha256="s",
                             resource_version="v", genome_build="GRCh38")
