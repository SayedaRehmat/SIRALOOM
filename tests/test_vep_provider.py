import hashlib
import json
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.app.adapters.annotation.normalizer import normalize_annotation_payload
from backend.app.adapters.annotation.vep import VEPProvider, VEPProviderError
from backend.app.domain.provider_contract import ProviderRawResult
from backend.app.domain.resource_source_contract import ResourceExecutionContract
from backend.app.domain.schemas import CanonicalVariant


def _host_path(value):
    if os.name == "nt" and isinstance(value, str) and value.startswith("/"):
        return str(Path(tempfile.gettempdir()) / "siraloom-vep-fixtures" / value.lstrip("/"))
    return value


def _contract(*, access_method="LOCAL", toolchain=None, vep_binary="/opt/vep/vep"):
    toolchain = toolchain if toolchain is not None else {
        "vep_binary": vep_binary,
        "cache_dir": "/resources/vep/115",
        "cache_version": "115",
        "assembly": "GRCh38",
        "fasta": "/resources/GRCh38.fa",
        "cache_manifest": "/resources/vep/115.manifest.json",
        "cache_manifest_sha256": "a" * 64,
        "cache_artifact_sha256": "b" * 64,
        "vep_binary_sha256": "c" * 64,
    }
    toolchain = {
        key: _host_path(value) if key in {"vep_binary", "cache_dir", "fasta", "cache_manifest"} else value
        for key, value in toolchain.items()
    }
    return ResourceExecutionContract(
        provider_id="VEP",
        provider_version="115",
        access_method=access_method,
        endpoint=None,
        location=_host_path("/resources/vep/115"),
        dataset="vep-cache",
        execution_scope="ORGANIZATION_MANAGED",
        toolchain=toolchain,
    )


def test_vep_provider_uses_only_the_governed_local_toolchain():
    provider = VEPProvider.from_execution_contract(_contract())

    assert provider.binary == _host_path("/opt/vep/vep")
    assert provider.cache_dir == _host_path("/resources/vep/115")
    assert provider.cache_version == "115"
    assert provider.assembly == "GRCh38"
    assert provider.fasta == _host_path("/resources/GRCh38.fa")
    assert provider.contract.provider_version == "115"


def test_vep_provider_rejects_nonlocal_execution():
    with pytest.raises(VEPProviderError, match="requires LOCAL/FILE/LOCAL_ONLY"):
        VEPProvider.from_execution_contract(
            _contract(access_method="HTTPS")
        )


def test_vep_provider_requires_explicit_cache_version():
    toolchain = {
        "vep_binary": "/opt/vep/vep",
        "cache_dir": "/resources/vep/115",
        "assembly": "GRCh38",
    }
    with pytest.raises(VEPProviderError, match="must declare cache_version"):
        VEPProvider.from_execution_contract(_contract(toolchain=toolchain))


@pytest.mark.parametrize(
    "argument",
    [
        "--input_file=/tmp/unapproved.vcf", "--help", "--plugin", "--refseq",
        "--symbol", "--transcript_version", "--hgvs", "--hgvsg", "--mane_select",
    ],
)
def test_vep_provider_rejects_extra_args_that_override_governed_paths(argument):
    toolchain = {
        "vep_binary": "/opt/vep/vep",
        "cache_dir": "/resources/vep/115",
        "cache_version": "115",
        "assembly": "GRCh38",
        "cache_manifest": "/resources/vep/115.manifest.json",
        "cache_manifest_sha256": "a" * 64,
        "cache_artifact_sha256": "b" * 64,
        "vep_binary_sha256": "c" * 64,
        "extra_args": [argument],
    }
    with pytest.raises(VEPProviderError, match="may not override governed"):
        VEPProvider.from_execution_contract(_contract(toolchain=toolchain))


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("vep_binary", "vep", "absolute vep_binary"),
        ("cache_dir", "vep-cache", "absolute cache_dir"),
        ("assembly", "", "pin assembly"),
    ],
)
def test_vep_requires_absolute_paths_and_explicit_assembly(field, value, message):
    toolchain = {
        "vep_binary": "/opt/vep/vep",
        "cache_dir": "/resources/vep/115",
        "cache_version": "115",
        "assembly": "GRCh38",
        "cache_manifest": "/resources/vep/115.manifest.json",
        "cache_manifest_sha256": "a" * 64,
        "cache_artifact_sha256": "b" * 64,
        "vep_binary_sha256": "c" * 64,
    }
    toolchain[field] = value

    with pytest.raises(VEPProviderError, match=message):
        VEPProvider.from_execution_contract(_contract(toolchain=toolchain))


def _normalize_consequences(transcripts):
    provider = VEPProvider.from_execution_contract(_contract())
    variant = CanonicalVariant(
        genome_build="GRCh38", chromosome="1", position=100, reference="A", alternate="G"
    )
    record = {
        "start": 100,
        "seq_region_name": "1",
        "allele_string": "A/G",
        "transcript_consequences": transcripts,
    }
    result = ProviderRawResult("annotate", [record], "fixture-sha256", {})
    return provider.normalize_result(
        result,
        inputs={"variants": [variant], "genome_build": "GRCh38"},
    ).observations[0]


def _vep_output_record(position=100, ref="A", alt="G"):
    return {
        "start": position,
        "seq_region_name": "1",
        "allele_string": f"{ref}/{alt}",
        "transcript_consequences": [],
    }


def _portable_contract():
    root = Path(tempfile.gettempdir()) / "siraloom-vep-test"
    toolchain = {
        "vep_binary": str(root / "vep"),
        "cache_dir": str(root / "cache"),
        "cache_version": "115",
        "assembly": "GRCh38",
        "cache_manifest": str(root / "cache-manifest.json"),
        "cache_manifest_sha256": "a" * 64,
        "cache_artifact_sha256": "b" * 64,
        "vep_binary_sha256": "c" * 64,
    }
    return _contract(toolchain=toolchain, vep_binary=toolchain["vep_binary"])


def test_vep_rejects_unrequested_output_alleles():
    provider = VEPProvider.from_execution_contract(_portable_contract())
    variant = CanonicalVariant(
        genome_build="GRCh38", chromosome="1", position=100, reference="A", alternate="G"
    )

    with pytest.raises(VEPProviderError, match="does not match a requested normalized allele"):
        provider.normalize_result(
            ProviderRawResult("annotate", [_vep_output_record(101)], "digest", {}),
            inputs={"variants": [variant], "genome_build": "GRCh38"},
        )


def test_vep_rejects_duplicate_output_for_a_requested_allele():
    provider = VEPProvider.from_execution_contract(_portable_contract())
    variant = CanonicalVariant(
        genome_build="GRCh38", chromosome="1", position=100, reference="A", alternate="G"
    )

    with pytest.raises(VEPProviderError, match="duplicate records"):
        provider.normalize_result(
            ProviderRawResult(
                "annotate", [_vep_output_record(), _vep_output_record()], "digest", {}
            ),
            inputs={"variants": [variant], "genome_build": "GRCh38"},
        )


def test_vep_rejects_duplicate_requested_alleles():
    provider = VEPProvider.from_execution_contract(_portable_contract())
    variant = CanonicalVariant(
        genome_build="GRCh38", chromosome="1", position=100, reference="A", alternate="G"
    )

    with pytest.raises(VEPProviderError, match="request contains duplicate"):
        provider.normalize_result(
            ProviderRawResult("annotate", [_vep_output_record()], "digest", {}),
            inputs={"variants": [variant, variant], "genome_build": "GRCh38"},
        )


def test_vep_joins_left_anchored_indel_by_submitted_record_identity():
    """Ensembl release 116 trims the shared VCF anchor in consequence coordinates.

    The independently specified ClinVar allele is BRCA1 NM_007294.4:c.68_69del,
    GRCh38 NC_000017.11:g.43124028_43124029delCT, represented in VCF as
    17:43124027 ACT>A. VEP reports the event as 17:43124028 CT/-.
    """
    provider = VEPProvider.from_execution_contract(_portable_contract())
    variant = CanonicalVariant(
        genome_build="GRCh38",
        chromosome="17",
        position=43124027,
        reference="ACT",
        alternate="A",
    )
    response = ProviderRawResult(
        "annotate",
        [{
            "id": "SIRALOOM_0",
            "input": "17 43124027 SIRALOOM_0 ACT A . PASS .",
            "start": 43124028,
            "end": 43124029,
            "seq_region_name": "17",
            "allele_string": "CT/-",
            "transcript_consequences": [{
                "transcript_id": "ENST00000357654",
                "gene_symbol": "BRCA1",
                "gene_id": "ENSG00000012048",
                "mane_select": "NM_007294.4",
                "canonical": 1,
                "consequence_terms": ["frameshift_variant"],
                "hgvsc": "ENST00000357654.9:c.68_69del",
                "hgvsp": "ENSP00000350283.3:p.Glu23ValfsTer17",
            }],
        }],
        "release-116-known-answer",
        {},
    )

    result = provider.normalize_result(
        response,
        inputs={"variants": [variant], "genome_build": "GRCh38"},
    ).observations[0]

    assert (result["chr"], result["pos"], result["ref"], result["alt"]) == (
        "17", 43124027, "ACT", "A"
    )
    assert result["gene_symbol"] == "BRCA1"
    assert result["transcript"] == "ENST00000357654"
    assert result["effect"] == "frameshift_variant"
    assert result["hgvsc"] == "ENST00000357654.9:c.68_69del"
    assert result["hgvsp"] == "ENSP00000350283.3:p.Glu23ValfsTer17"


def test_vep_rejects_input_identity_whose_alleles_do_not_match_request():
    provider = VEPProvider.from_execution_contract(_portable_contract())
    variant = CanonicalVariant(
        genome_build="GRCh38", chromosome="17", position=43124027,
        reference="ACT", alternate="A",
    )

    with pytest.raises(VEPProviderError, match="do not match"):
        provider.normalize_result(
            ProviderRawResult(
                "annotate",
                [{
                    "id": "SIRALOOM_0",
                    "input": "17 43124027 SIRALOOM_0 ACT G . PASS .",
                    "start": 43124028,
                    "seq_region_name": "17",
                    "allele_string": "CT/-",
                    "transcript_consequences": [],
                }],
                "fixture",
                {},
            ),
            inputs={"variants": [variant], "genome_build": "GRCh38"},
        )


def _manifested_toolchain(tmp_path, binary, *, vep_version=None):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(exist_ok=True)
    cache_file = cache_dir / "fixture.dat"
    cache_file.write_bytes(b"qualified fixture cache bytes")
    cache_artifact_sha256 = "b" * 64
    document = {
        "schema": "siraloom.vep-cache-manifest.v1",
        "cache_version": "115",
        "species": "homo_sapiens",
        "assembly": "GRCh38",
        "source_artifact_sha256": cache_artifact_sha256,
        "files": [{
            "path": "fixture.dat",
            "sha256": hashlib.sha256(cache_file.read_bytes()).hexdigest(),
            "size_bytes": cache_file.stat().st_size,
        }],
    }
    manifest = tmp_path / "vep-cache-manifest.json"
    manifest.write_text(json.dumps(document, sort_keys=True), encoding="utf-8")
    toolchain = {
        "vep_binary": str(binary),
        "cache_dir": str(cache_dir),
        "cache_version": "115",
        "assembly": "GRCh38",
        "cache_manifest": str(manifest),
        "cache_manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
        "cache_artifact_sha256": cache_artifact_sha256,
        "vep_binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
    }
    if vep_version:
        toolchain["vep_version"] = vep_version
    return toolchain, cache_file


def test_vep_prefers_one_mane_select_transcript_over_canonical():
    consequence = _normalize_consequences([
        {"transcript_id": "ENST_CANONICAL", "canonical": 1, "gene_symbol": "GENE1"},
        {
            "transcript_id": "ENST_MANE",
            "mane_select": "NM_000001.1",
            "gene_symbol": "GENE1",
            "consequence_terms": ["missense_variant"],
        },
    ])

    assert consequence["transcript"] == "ENST_MANE"
    assert consequence["transcript_selection"] == {
        "status": "SELECTED_MANE_SELECT",
        "policy": "MANE_SELECT_ELSE_CANONICAL_PER_GENE_THEN_MOST_SEVERE_CONSEQUENCE",
        "selected_transcript_id": "ENST_MANE",
    }
    assert normalize_annotation_payload("VEP", consequence)["transcript_selection"] == consequence[
        "transcript_selection"
    ]


@pytest.mark.parametrize(
    ("transcripts", "expected_status"),
    [
        ([{"transcript_id": "ENST_FIRST", "gene_symbol": "GENE1"}], "NO_PREFERRED_TRANSCRIPT"),
        (
            [
                {"transcript_id": "ENST_CANONICAL_1", "canonical": 1},
                {"transcript_id": "ENST_CANONICAL_2", "canonical": 1},
            ],
            "AMBIGUOUS_CANONICAL",
        ),
        (
            [
                {"transcript_id": "ENST_MANE_1", "mane_select": "NM_1"},
                {"transcript_id": "ENST_MANE_2", "mane_select": "NM_2"},
            ],
            "AMBIGUOUS_MANE_SELECT",
        ),
    ],
)
def test_vep_does_not_select_first_or_ambiguous_transcript(transcripts, expected_status):
    consequence = _normalize_consequences(transcripts)

    assert consequence["transcript"] is None
    assert consequence["gene_symbol"] is None
    assert consequence["effect"] == ""
    assert consequence["consequences"] == transcripts
    assert consequence["transcript_selection"]["status"] == expected_status


@pytest.mark.parametrize(
    ("transcripts", "expected_id", "expected_status"),
    [
        ([{"transcript_id": "ENST_MANE_1", "mane_select": "NM_1", "gene_symbol": "GENE1", "consequence_terms": ["missense_variant"]},
          {"transcript_id": "ENST_MANE_2", "mane_select": "NM_2", "gene_symbol": "GENE2", "consequence_terms": ["intron_variant"], "pick": 1}],
         "ENST_MANE_1", "SELECTED_MANE_SELECT_BY_CONSEQUENCE"),
        # Timothy syndrome, CACNA1C p.Gly406Arg (Ensembl's answer for 12:2504538 G>A): only an intron on MANE Select.
        ([{"transcript_id": "ENST00000399655", "mane_select": "NM_000719.7", "canonical": 1, "gene_id": "G", "gene_symbol": "CACNA1C",
           "consequence_terms": ["intron_variant"], "pick": 1},
          {"transcript_id": "ENST00000399603", "mane_plus_clinical": "NM_001167623.2", "gene_id": "G", "gene_symbol": "CACNA1C",
           "consequence_terms": ["missense_variant", "splice_region_variant"]}],
         "ENST00000399603", "SELECTED_MANE_PLUS_CLINICAL"),
        # 9:35658023: an insertion directly before RMRP, and beside CCDC107, which it cannot harm.
        ([{"transcript_id": "ENST_CC", "mane_select": "NM_1", "gene_id": "G1", "gene_symbol": "CCDC107", "distance": 262,
           "consequence_terms": ["upstream_gene_variant"], "pick": 1},
          {"transcript_id": "ENST_RM", "canonical": 1, "gene_id": "G2", "gene_symbol": "RMRP", "distance": 4, "consequence_terms": ["upstream_gene_variant"]}],
         "ENST_RM", "SELECTED_RNA_GENE_THAT_STARTS_HERE"),
        # CPT2 beside a read-through model without a name.
        ([{"transcript_id": "ENST_C", "mane_select": "NM_000098.3", "gene_id": "G1", "gene_symbol": "CPT2", "consequence_terms": ["inframe_deletion"]},
          {"transcript_id": "ENST_R", "canonical": 1, "gene_id": "G2", "consequence_terms": ["splice_acceptor_variant"]}],
         "ENST_C", "SELECTED_MANE_SELECT"),
        # APC promoter 1B (5:112707526): only other transcripts reach it; the gene was left empty.
        ([{"transcript_id": "ENST_Z", "gene_id": "G", "gene_symbol": "APC", "consequence_terms": ["intron_variant"]},
          {"transcript_id": "ENST_Y", "gene_id": "G", "gene_symbol": "APC", "consequence_terms": ["5_prime_UTR_variant"]}],
         "ENST_Y", "SELECTED_OTHER_TRANSCRIPT"),
        # Damaged equally: MANE Select stays the one that is reported.
        ([{"transcript_id": "ENST_S", "mane_select": "NM_1", "gene_id": "G", "gene_symbol": "LMNA", "consequence_terms": ["missense_variant"]},
          {"transcript_id": "ENST_P", "mane_plus_clinical": "NM_2", "gene_id": "G", "gene_symbol": "LMNA", "consequence_terms": ["missense_variant"]}],
         "ENST_S", "SELECTED_MANE_SELECT"),
        # The rest of the patients' miss: CDK10 c.609-1G>A lies 2 kb behind SPATA2L, which VEP picks on transcript quality.
        ([{"transcript_id": "ENST00000289805", "mane_select": "NM_152339.4", "canonical": 1, "gene_id": "G1", "gene_symbol": "SPATA2L",
           "consequence_terms": ["downstream_gene_variant"], "pick": 1},
          {"transcript_id": "ENST00000353379", "mane_select": "NM_052988.5", "canonical": 1, "gene_id": "G2", "gene_symbol": "CDK10",
           "consequence_terms": ["splice_acceptor_variant"]},
          {"transcript_id": "ENST00000505733", "gene_id": "G2", "gene_symbol": "CDK10",
           "consequence_terms": ["splice_acceptor_variant", "non_coding_transcript_variant"]}],
         "ENST00000353379", "SELECTED_MANE_SELECT_BY_CONSEQUENCE"),
        # Equal consequences: VEP's pick decides.
        ([{"transcript_id": "ENST_A", "mane_select": "NM_1", "gene_symbol": "GENE1", "consequence_terms": ["missense_variant"]},
          {"transcript_id": "ENST_B", "mane_select": "NM_2", "gene_symbol": "GENE2", "consequence_terms": ["missense_variant"], "pick": 1}],
         "ENST_B", "SELECTED_MANE_SELECT_BY_VEP_PICK"),
        # An RNA gene that causes disease is used when the neighbour with a MANE transcript is only beside the variant.
        ([{"transcript_id": "ENST_CCDC107", "mane_select": "NM_1", "gene_symbol": "CCDC107", "consequence_terms": ["upstream_gene_variant"], "pick": 1},
          {"transcript_id": "ENST_RMRP", "canonical": 1, "gene_symbol": "RMRP", "consequence_terms": ["non_coding_transcript_exon_variant"]}],
         "ENST_RMRP", "SELECTED_CANONICAL_BY_CONSEQUENCE"),
        # Any other non-coding gene never takes a variant away from a protein-coding one.
        ([{"transcript_id": "ENST_COD", "mane_select": "NM_1", "gene_symbol": "GENE1", "consequence_terms": ["intron_variant"]},
          {"transcript_id": "ENST_AS1", "canonical": 1, "gene_symbol": "GENE1-AS1",
           "consequence_terms": ["splice_donor_variant", "non_coding_transcript_variant"], "pick": 1}],
         "ENST_COD", "SELECTED_MANE_SELECT"),
        ([{"transcript_id": "ENST_C1", "canonical": 1, "gene_symbol": "GENE1", "consequence_terms": ["stop_gained"], "pick": 1},
          {"transcript_id": "ENST_C2", "canonical": 1, "gene_symbol": "GENE1-AS1", "consequence_terms": ["non_coding_transcript_exon_variant"]}],
         "ENST_C1", "SELECTED_CANONICAL_BY_CONSEQUENCE"),
    ],
)
def test_the_gene_the_variant_damages_most_is_chosen(transcripts, expected_id, expected_status):
    """Regression for the AWS truth-set run: 138 of 1,250 variants (overlapping genes with several
    MANE Select/canonical transcripts) got no gene, transcript or consequence, so triage missed them."""
    consequence = _normalize_consequences(transcripts)
    assert consequence["transcript"] == expected_id
    assert consequence["transcript_selection"]["status"] == expected_status


def test_vep_rejects_malformed_transcript_consequence_response():
    provider = VEPProvider.from_execution_contract(_contract())
    result = ProviderRawResult(
        "annotate",
        [{"transcript_consequences": {"transcript_id": "ENST1"}}],
        "fixture-sha256",
        {},
    )

    with pytest.raises(VEPProviderError, match="list of objects"):
        provider.validate_response(result)


def test_vep_annotation_verifies_pinned_binary_and_offline_cache(monkeypatch, tmp_path):
    binary = tmp_path / "vep"
    binary.write_text("fixture VEP executable identity", encoding="utf-8")
    toolchain, _cache_file = _manifested_toolchain(tmp_path, binary)
    provider = VEPProvider.from_execution_contract(_contract(toolchain=toolchain))
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        if command[-1] == "--help":
            return SimpleNamespace(returncode=0, stdout="ensembl-vep 115.2", stderr="")
        return SimpleNamespace(
            returncode=0,
            stdout="Cache version 115; species homo_sapiens; assembly GRCh38",
            stderr="",
        )

    monkeypatch.setattr("backend.app.adapters.annotation.vep.subprocess.run", fake_run)
    monkeypatch.setattr(
        provider,
        "execute",
        lambda request: ProviderRawResult(
            "annotate",
            [{
                "start": 100,
                "seq_region_name": "1",
                "allele_string": "A/G",
                "transcript_consequences": [{"transcript_id": "ENST1", "canonical": 1}],
            }],
            "fixture-response-digest",
            {},
        ),
    )
    variant = CanonicalVariant(
        genome_build="GRCh38", chromosome="1", position=100, reference="A", alternate="G"
    )

    output = provider.annotate([variant], {"genome": "hg38"})

    assert len(calls) == 2
    assert "--offline" in calls[1]
    assert "--cache" in calls[1]
    assert calls[1][calls[1].index("--assembly") + 1] == "GRCh38"
    assert output[0]["_siraloom_annotation_provenance"]["runtime_check"]["status"] == "VERIFIED"
    assert output[0]["_siraloom_annotation_provenance"]["runtime_check"]["vep_version"] == "115.2"
    assert output[0]["_siraloom_annotation_provenance"]["runtime_check"]["vep_binary_sha256"]
    # The workflow matches every record's provenance against the provider's
    # identity, and stores that identity on annotation rows: both must be the
    # contract's pinned release, never a placeholder.
    assert provider.provider_version == "115"
    assert output[0]["_siraloom_annotation_provenance"]["provider"] == provider.provider_id
    assert output[0]["_siraloom_annotation_provenance"]["provider_version"] == provider.provider_version
    assert output[0]["_siraloom_annotation_provenance"]["runtime_check"]["cache_tree_sha256"]
    assert output[0]["_siraloom_annotation_provenance"]["runtime_check"]["cache_manifest_sha256"]


@pytest.mark.parametrize(
    ("assembly", "with_fasta", "expected_options"),
    [
        (
            "GRCh38",
            True,
            {"--canonical", "--symbol", "--transcript_version", "--flag_pick", "--mane", "--hgvs", "--hgvsg"},
        ),
        (
            "GRCh37",
            False,
            {"--canonical", "--symbol", "--transcript_version", "--flag_pick"},
        ),
    ],
)
def test_vep_execution_requests_and_records_versioned_transcript_annotations(
    monkeypatch, assembly, with_fasta, expected_options
):
    toolchain = dict(_contract().toolchain)
    toolchain["assembly"] = assembly
    if not with_fasta:
        toolchain.pop("fasta")
    provider = VEPProvider.from_execution_contract(_contract(toolchain=toolchain))
    calls = []

    class Completed:
        returncode = 0

        def communicate(self, timeout):
            assert timeout == 300
            output_path = Path(calls[-1][calls[-1].index("--output_file") + 1])
            output_path.write_text(
                json.dumps({
                    "start": 100,
                    "seq_region_name": "1",
                    "allele_string": "A/G",
                    "transcript_consequences": [],
                }) + "\n",
                encoding="utf-8",
            )
            return "", ""

    def fake_popen(command, **_kwargs):
        calls.append(command)
        return Completed()

    monkeypatch.setattr("backend.app.adapters.annotation.vep.subprocess.Popen", fake_popen)
    variant = CanonicalVariant(
        genome_build=assembly, chromosome="1", position=100, reference="A", alternate="G"
    )
    request = provider.prepare_request(
        "annotate", {"variants": [variant], "genome_build": assembly}
    )

    result = provider.execute(request)

    command = calls[0]
    assert expected_options <= set(command)
    assert result.metadata["annotation_options"] == [
        option for option in (
            "--canonical", "--symbol", "--transcript_version", "--flag_pick", "--mane", "--hgvs", "--hgvsg"
        ) if option in expected_options
    ]
    assert result.payload[0]["allele_string"] == "A/G"
    normalized = provider.normalize_result(
        result,
        inputs={"variants": [variant], "genome_build": assembly},
    )
    assert normalized.observations[0]["_siraloom_annotation_provenance"]["annotation_options"] == (
        result.metadata["annotation_options"]
    )


def test_vep_rejects_binary_release_mismatch_before_loading_cache(monkeypatch, tmp_path):
    binary = tmp_path / "vep"
    binary.write_text("fixture VEP executable identity", encoding="utf-8")
    toolchain, _cache_file = _manifested_toolchain(tmp_path, binary)
    provider = VEPProvider.from_execution_contract(_contract(toolchain=toolchain))
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=0, stdout="ensembl-vep 114.9", stderr="")

    monkeypatch.setattr("backend.app.adapters.annotation.vep.subprocess.run", fake_run)

    with pytest.raises(VEPProviderError, match="does not match governed release"):
        provider.verify_local_runtime("GRCh38")

    assert len(calls) == 1


def test_vep_honors_full_binary_patch_version_when_configured(monkeypatch, tmp_path):
    binary = tmp_path / "vep"
    binary.write_text("fixture VEP executable identity", encoding="utf-8")
    toolchain, _cache_file = _manifested_toolchain(tmp_path, binary, vep_version="115.1")
    provider = VEPProvider.from_execution_contract(_contract(toolchain=toolchain))
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=0, stdout="ensembl-vep 115.2", stderr="")

    monkeypatch.setattr("backend.app.adapters.annotation.vep.subprocess.run", fake_run)

    with pytest.raises(VEPProviderError, match="does not match governed release"):
        provider.verify_local_runtime("GRCh38")

    assert len(calls) == 1


def test_vep_blocks_when_offline_cache_cannot_be_loaded(monkeypatch, tmp_path):
    binary = tmp_path / "vep"
    binary.write_text("fixture VEP executable identity", encoding="utf-8")
    toolchain, _cache_file = _manifested_toolchain(tmp_path, binary)
    provider = VEPProvider.from_execution_contract(_contract(toolchain=toolchain))
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        if command[-1] == "--help":
            return SimpleNamespace(returncode=0, stdout="ensembl-vep 115.2", stderr="")
        return SimpleNamespace(returncode=1, stdout="cache release missing", stderr="")

    monkeypatch.setattr("backend.app.adapters.annotation.vep.subprocess.run", fake_run)

    with pytest.raises(VEPProviderError, match="could not load the governed cache offline"):
        provider.verify_local_runtime("GRCh38")

    assert len(calls) == 2


def test_vep_blocks_cache_file_modified_after_manifest_creation(monkeypatch, tmp_path):
    binary = tmp_path / "vep"
    binary.write_text("fixture VEP executable identity", encoding="utf-8")
    toolchain, cache_file = _manifested_toolchain(tmp_path, binary)
    cache_file.write_bytes(b"changed after approval")
    provider = VEPProvider.from_execution_contract(_contract(toolchain=toolchain))
    monkeypatch.setattr(
        "backend.app.adapters.annotation.vep.subprocess.run",
        lambda *_args, **_kwargs: pytest.fail("VEP must not execute when cache integrity fails"),
    )

    with pytest.raises(VEPProviderError, match="does not match its manifest"):
        provider.verify_local_runtime("GRCh38")


def test_vep_blocks_binary_changed_after_contract_pinning(monkeypatch, tmp_path):
    binary = tmp_path / "vep"
    binary.write_text("pinned binary bytes", encoding="utf-8")
    toolchain, _cache_file = _manifested_toolchain(tmp_path, binary)
    provider = VEPProvider.from_execution_contract(_contract(toolchain=toolchain))
    binary.write_text("different binary bytes", encoding="utf-8")
    monkeypatch.setattr(
        "backend.app.adapters.annotation.vep.subprocess.run",
        lambda *_args, **_kwargs: pytest.fail("VEP must not run when binary digest differs"),
    )

    with pytest.raises(VEPProviderError, match="binary SHA-256 does not match"):
        provider.verify_local_runtime("GRCh38")


def test_vep_blocks_unlisted_cache_file(monkeypatch, tmp_path):
    binary = tmp_path / "vep"
    binary.write_text("fixture VEP executable identity", encoding="utf-8")
    toolchain, cache_file = _manifested_toolchain(tmp_path, binary)
    (cache_file.parent / "unlisted.dat").write_bytes(b"unqualified cache data")
    provider = VEPProvider.from_execution_contract(_contract(toolchain=toolchain))
    monkeypatch.setattr(
        "backend.app.adapters.annotation.vep.subprocess.run",
        lambda *_args, **_kwargs: pytest.fail("VEP must not execute when cache manifest is incomplete"),
    )

    with pytest.raises(VEPProviderError, match="contains an unlisted file"):
        provider.verify_local_runtime("GRCh38")


def test_vep_rejects_symlinked_cache_root(monkeypatch, tmp_path):
    binary = tmp_path / "vep"
    binary.write_text("fixture VEP executable identity", encoding="utf-8")
    toolchain, cache_file = _manifested_toolchain(tmp_path, binary)
    actual_cache = cache_file.parent
    cache_link = tmp_path / "cache-link"
    try:
        cache_link.symlink_to(actual_cache, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"symlink creation is unavailable in this test environment: {exc}")
    toolchain["cache_dir"] = str(cache_link)
    provider = VEPProvider.from_execution_contract(_contract(toolchain=toolchain))
    monkeypatch.setattr(
        "backend.app.adapters.annotation.vep.subprocess.run",
        lambda *_args, **_kwargs: pytest.fail("VEP must not run with a symlinked cache root"),
    )

    with pytest.raises(VEPProviderError, match="cache directory cannot be a symlink"):
        provider.verify_local_runtime("GRCh38")


def test_vep_rejects_analysis_assembly_different_from_resource_assembly(monkeypatch):
    provider = VEPProvider.from_execution_contract(_contract())
    calls = []
    monkeypatch.setattr(
        "backend.app.adapters.annotation.vep.subprocess.run",
        lambda *args, **kwargs: calls.append(args),
    )

    with pytest.raises(VEPProviderError, match="does not match analysis assembly"):
        provider.verify_local_runtime("GRCh37")

    assert calls == []


def test_vep_uses_persistent_common_executor_when_environment_is_assigned(monkeypatch, tmp_path):
    binary = tmp_path / "vep"
    binary.write_text("fixture VEP executable identity", encoding="utf-8")
    toolchain, _cache_file = _manifested_toolchain(tmp_path, binary, vep_version="115.2")
    toolchain["execution_profile_id"] = "vep-115-linux-amd64"
    provider = VEPProvider.from_execution_contract(_contract(toolchain=toolchain))
    cache_check = provider._verify_cache_manifest("GRCh38")
    provider.verify_local_runtime = lambda _assembly: {
        "status": "VERIFIED",
        "cache_tree_sha256": cache_check["tree_sha256"],
    }
    provider._runtime_checks["GRCh38"] = {
        "status": "VERIFIED",
        "cache_tree_sha256": cache_check["tree_sha256"],
    }

    environment = SimpleNamespace(profile_json={"runtime_image_digest": None})
    calls = []
    published = []

    class FakePersistentService:
        organization_id = __import__("uuid").uuid4()
        analysis_id = __import__("uuid").uuid4()
        environment_registration_id = __import__("uuid").uuid4()
        db = SimpleNamespace(get=lambda _model, _identifier: environment)

        def execute(self, profile, request, *, artifact_publisher=None):
            calls.append((profile, request))
            output_path = Path(request.outputs[0].path)
            output_path.write_text(
                json.dumps({
                    "start": 100,
                    "seq_region_name": "1",
                    "allele_string": "A/G",
                    "transcript_consequences": [],
                }) + "\n",
                encoding="utf-8",
            )
            output_sha = hashlib.sha256(output_path.read_bytes()).hexdigest()
            provenance = SimpleNamespace(exit_code=0)
            result = SimpleNamespace(result=SimpleNamespace(
                provenance=provenance,
                stdout="",
                stderr="",
            ), record_id=__import__("uuid").uuid4())
            if artifact_publisher:
                published.append(artifact_publisher(request, result, result.record_id))
            return result

    provider.persistent_execution_service = FakePersistentService()
    provider.persistent_artifact_publisher = (
        lambda request, result, record_id: {"vep-output.json": record_id}
    )
    variant = CanonicalVariant(
        genome_build="GRCh38", chromosome="1", position=100, reference="A", alternate="G"
    )
    request = provider.prepare_request(
        "annotate", {"variants": [variant], "genome_build": "GRCh38"}
    )

    result = provider.execute(request)

    assert len(calls) == 1
    profile, tool_request = calls[0]
    assert profile.tool_id == "ensembl-vep"
    assert profile.profile_id == "vep-115-linux-amd64"
    assert tool_request.operation == "annotate"
    assert tool_request.inputs[0].name == "vep-input.vcf"
    assert tool_request.outputs[0].name == "vep-output.json"
    cache_binding = next(
        item for item in tool_request.resources
        if item.resource_id.startswith("ensembl-vep-cache-tree:")
    )
    assert Path(cache_binding.path) == Path(provider.cache_dir)
    assert cache_binding.sha256 == cache_check["tree_sha256"]
    assert result.metadata["tool_execution_record_id"]
    assert result.payload[0]["allele_string"] == "A/G"


def test_vep_fork_shares_cpus_with_concurrent_analyses(monkeypatch):
    import os

    from backend.app.adapters.annotation import vep
    from backend.app.config import settings

    monkeypatch.setattr(os, "sched_getaffinity", lambda _pid: set(range(16)), raising=False)
    monkeypatch.setattr(settings, "vep_fork", 0)
    monkeypatch.setattr(settings, "celery_concurrency", 4)
    assert vep._vep_fork_count() == 4
    monkeypatch.setattr(settings, "celery_concurrency", 1)
    assert vep._vep_fork_count() == 8  # capped
    monkeypatch.setattr(settings, "vep_fork", 2)
    assert vep._vep_fork_count() == 2


def test_vep_records_intergenic_consequence_for_alleles_outside_transcripts():
    """Local HG002 run: intergenic alleles had an empty effect and entered the candidate scope."""
    provider = VEPProvider.from_execution_contract(_portable_contract())
    variant = CanonicalVariant(genome_build="GRCh38", chromosome="1", position=100, reference="A", alternate="G")
    record = {**_vep_output_record(), "most_severe_consequence": "intergenic_variant",
              "intergenic_consequences": [{"consequence_terms": ["intergenic_variant"], "impact": "MODIFIER"}]}
    observation = provider.normalize_result(
        ProviderRawResult("annotate", [record], "digest", {}),
        inputs={"variants": [variant], "genome_build": "GRCh38"},
    ).observations[0]
    assert observation["effect"] == "intergenic_variant"
    assert normalize_annotation_payload("VEP", observation)["effect"] == "intergenic_variant"


def _input_record(index, variant):
    return {
        "id": f"SIRALOOM_{index}",
        "input": f"{variant.chromosome}\t{variant.position}\tSIRALOOM_{index}\t{variant.reference}\t{variant.alternate}\t.\t.\t.",
        "transcript_consequences": [],
    }


def _variants(count):
    return [
        CanonicalVariant(genome_build="GRCh38", chromosome="1", position=100 + i, reference="A", alternate="G")
        for i in range(count)
    ]


def test_records_vep_declines_with_a_reason_are_quarantined_not_fatal():
    """Bounded quarantine: a record VEP skips with a stated reason becomes an explicit 'not annotated' row."""
    provider = VEPProvider.from_execution_contract(_portable_contract())
    variants = _variants(10)
    records = [_input_record(i, v) for i, v in enumerate(variants) if i != 3]
    result = ProviderRawResult("annotate", records, "digest", {"vep_skipped_reasons": {3: "Chromosome not found"}})

    normalized = provider.normalize_result(result, inputs={"variants": variants, "genome_build": "GRCh38"})

    assert len(normalized.observations) == 10
    quarantined = [r for r in normalized.observations if r.get("annotation_quarantine")]
    assert len(quarantined) == 1
    assert quarantined[0]["pos"] == 103
    assert quarantined[0]["annotation_quarantine"]["reason"] == "Chromosome not found"


def test_records_vep_leaves_out_without_a_reason_still_stop_the_batch():
    provider = VEPProvider.from_execution_contract(_portable_contract())
    variants = _variants(10)
    records = [_input_record(i, v) for i, v in enumerate(variants) if i != 3]

    with pytest.raises(VEPProviderError, match="unexplained=1"):
        provider.normalize_result(
            ProviderRawResult("annotate", records, "digest", {}),
            inputs={"variants": variants, "genome_build": "GRCh38"},
        )


def test_more_declined_records_than_the_bounded_share_stop_the_batch():
    """Many skipped records mean a systematic problem (build, cache, naming), not odd records."""
    provider = VEPProvider.from_execution_contract(_portable_contract())
    variants = _variants(20)
    records = [_input_record(i, v) for i, v in enumerate(variants) if i >= 6]
    reasons = {i: "Chromosome not found" for i in range(6)}

    with pytest.raises(VEPProviderError, match="allowed=5"):
        provider.normalize_result(
            ProviderRawResult("annotate", records, "digest", {"vep_skipped_reasons": reasons}),
            inputs={"variants": variants, "genome_build": "GRCh38"},
        )


def test_duplicate_alleles_in_one_batch_are_annotated_once(monkeypatch):
    """Lab run 16 Dec: a DRAGEN whole genome failed annotation with 'VEP request contains duplicate normalized
    alleles' (overlapping records normalizing to the same allele)."""
    provider = VEPProvider.from_execution_contract(_portable_contract())
    variant = CanonicalVariant(genome_build="GRCh38", chromosome="1", position=100, reference="A", alternate="G")
    twin = CanonicalVariant(genome_build="GRCh38", chromosome="1", position=100, reference="A", alternate="G")
    other = CanonicalVariant(genome_build="GRCh38", chromosome="1", position=101, reference="C", alternate="T")
    seen = {}

    monkeypatch.setattr(provider, "verify_local_runtime", lambda build: {})

    def fake_execute(request):
        seen["variants"] = request.payload["variants"]
        return ProviderRawResult("annotate", [_input_record(i, v) for i, v in enumerate(request.payload["variants"])],
                                 "digest", {})

    monkeypatch.setattr(provider, "execute", fake_execute)
    observations = provider.annotate([variant, twin, other], {"genome_build": "GRCh38"})
    assert len(seen["variants"]) == 2
    assert sorted(o["pos"] for o in observations) == [100, 101]
