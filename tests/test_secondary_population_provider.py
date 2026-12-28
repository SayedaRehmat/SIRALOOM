import hashlib
from types import SimpleNamespace

import pytest

from backend.app.adapters.population.secondary import (
    LocalTabixSecondaryPopulationProvider,
    SecondaryPopulationProviderError,
)


def contract(**toolchain):
    from backend.app.domain.resource_source_contract import ResourceExecutionContract
    return ResourceExecutionContract(
        provider_id="1000GENOMES", provider_version="phase3", access_method="LOCAL",
        endpoint=None, location="/resources/1000g.vcf.gz", dataset="phase3",
        execution_scope="ORGANIZATION_MANAGED", toolchain=toolchain,
    )


def test_requires_explicit_info_mapping():
    with pytest.raises(SecondaryPopulationProviderError, match="info_fields"):
        LocalTabixSecondaryPopulationProvider.from_execution_contract(contract())


def test_reads_alt_specific_fields(monkeypatch):
    provider = LocalTabixSecondaryPopulationProvider.from_execution_contract(contract(
        info_fields={"AC": "AC", "AN": "AN", "AF": "AF", "HOM_ALT": "nhomalt"},
        population_code="GLOBAL", population_label="1000 Genomes Phase 3",
    ))
    monkeypatch.setattr(
        "backend.app.adapters.population.secondary.subprocess.run",
        lambda *a, **k: SimpleNamespace(
            returncode=0, stderr="",
            stdout="1\t100\trs1\tA\tC,G\t.\tPASS\tAC=2,4;AN=100;AF=0.02,0.04;nhomalt=0,1\n",
        ),
    )
    variant = SimpleNamespace(chromosome="1", position=100, reference="A", alternate="G")
    obs = provider.query_variant(variant)[0]
    assert (obs.allele_count, obs.allele_number, obs.allele_frequency, obs.homozygote_count) == (4, 100, 0.04, 1)
    assert len(obs.request_fingerprint) == 64
    assert len(obs.response_sha256) == 64
    assert obs.request_metadata["alternate"] == "G"
    assert obs.observed_at


def test_no_match_still_returns_query_and_response_provenance(monkeypatch):
    provider = LocalTabixSecondaryPopulationProvider.from_execution_contract(contract(
        info_fields={"AC": "AC", "AN": "AN"},
    ))
    response = "1\t100\trs1\tA\tC\t.\tPASS\tAC=1;AN=100\n"
    monkeypatch.setattr(
        "backend.app.adapters.population.secondary.subprocess.run",
        lambda *a, **k: SimpleNamespace(returncode=0, stderr="", stdout=response),
    )
    variant = SimpleNamespace(chromosome="1", position=100, reference="A", alternate="G")

    observations, provenance = provider.query_variant_with_provenance(variant)

    assert observations == []
    assert len(provenance["request_fingerprint"]) == 64
    assert provenance["response_sha256"] == hashlib.sha256(response.encode()).hexdigest()
    assert provenance["request_metadata"]["alternate"] == "G"
    assert provenance["observed_at"]
    assert provenance["query_outcome"] == "NO_MATCH"


def test_contig_matching_is_exact_by_default(monkeypatch):
    provider = LocalTabixSecondaryPopulationProvider.from_execution_contract(contract(
        info_fields={"AF": "AF"},
    ))
    monkeypatch.setattr(
        "backend.app.adapters.population.secondary.subprocess.run",
        lambda *a, **k: SimpleNamespace(
            returncode=0, stderr="",
            stdout="chr1	100	rs1	A	G	.	PASS	AF=0.02\n",
        ),
    )
    variant = SimpleNamespace(chromosome="1", position=100, reference="A", alternate="G")
    assert provider.query_variant(variant) == []


def test_contig_aliasing_requires_explicit_contract_policy(monkeypatch):
    provider = LocalTabixSecondaryPopulationProvider.from_execution_contract(contract(
        info_fields={"AF": "AF", "AN": "AN"},
        contig_policy="CHR_PREFIX",
    ))
    monkeypatch.setattr(
        "backend.app.adapters.population.secondary.subprocess.run",
        lambda *a, **k: SimpleNamespace(
            returncode=0, stderr="",
            stdout="chr1	100	rs1	A	G	.	PASS	AF=0.02;AN=100\n",
        ),
    )
    variant = SimpleNamespace(chromosome="1", position=100, reference="A", alternate="G")
    assert provider.query_variant(variant)[0].allele_frequency == 0.02


def test_af_without_allele_number_is_not_exposed(monkeypatch):
    provider = LocalTabixSecondaryPopulationProvider.from_execution_contract(contract(
        info_fields={"AF": "AF"},
    ))
    monkeypatch.setattr(
        "backend.app.adapters.population.secondary.subprocess.run",
        lambda *a, **k: SimpleNamespace(
            returncode=0, stderr="",
            stdout="1\t100\trs1\tA\tG\t.\tPASS\tAF=0.02\n",
        ),
    )
    variant = SimpleNamespace(chromosome="1", position=100, reference="A", alternate="G")
    observation = provider.query_variant(variant)[0]
    assert observation.allele_number is None
    assert observation.allele_frequency is None
    assert observation.availability == "NOT_AVAILABLE"


@pytest.mark.parametrize(
    ("info", "message"),
    [
        ("AC=2;AN=-1;AF=0.02", "allele number cannot be negative"),
        ("AC=-1;AN=100;AF=0.02", "allele count cannot be negative"),
        ("AC=101;AN=100;AF=1.0", "cannot exceed allele number"),
        ("AC=1;AN=100;AF=0.02", "inconsistent with AC/AN"),
        ("AC=1;AN=100;AF=0", "inconsistent with AC/AN"),
        ("AC=1;AN=100;AF=1.2", "between 0 and 1"),
        ("AC=1;AN=100;AF=NaN", "must be finite"),
    ],
)
def test_rejects_invalid_or_inconsistent_population_frequency(monkeypatch, info, message):
    provider = LocalTabixSecondaryPopulationProvider.from_execution_contract(contract(
        info_fields={"AC": "AC", "AN": "AN", "AF": "AF"},
    ))
    monkeypatch.setattr(
        "backend.app.adapters.population.secondary.subprocess.run",
        lambda *a, **k: SimpleNamespace(
            returncode=0, stderr="",
            stdout=f"1\t100\trs1\tA\tG\t.\tPASS\t{info}\n",
        ),
    )
    variant = SimpleNamespace(chromosome="1", position=100, reference="A", alternate="G")
    with pytest.raises(SecondaryPopulationProviderError, match=message):
        provider.query_variant(variant)


def test_rounded_source_af_is_validated_then_normalized_from_counts(monkeypatch):
    provider = LocalTabixSecondaryPopulationProvider.from_execution_contract(contract(
        info_fields={"AC": "AC", "AN": "AN", "AF": "AF"},
    ))
    monkeypatch.setattr(
        "backend.app.adapters.population.secondary.subprocess.run",
        lambda *a, **k: SimpleNamespace(
            returncode=0, stderr="",
            stdout="1\t100\trs1\tA\tG\t.\tPASS\tAC=1;AN=300;AF=0.0033\n",
        ),
    )
    variant = SimpleNamespace(chromosome="1", position=100, reference="A", alternate="G")

    observation = provider.query_variant(variant)[0]

    assert observation.allele_frequency == 1 / 300


def test_zero_allele_number_never_produces_af(monkeypatch):
    provider = LocalTabixSecondaryPopulationProvider.from_execution_contract(contract(
        info_fields={"AC": "AC", "AN": "AN", "AF": "AF"},
    ))
    monkeypatch.setattr(
        "backend.app.adapters.population.secondary.subprocess.run",
        lambda *a, **k: SimpleNamespace(
            returncode=0, stderr="",
            stdout="1\t100\trs1\tA\tG\t.\tPASS\tAC=0;AN=0;AF=0\n",
        ),
    )
    variant = SimpleNamespace(chromosome="1", position=100, reference="A", alternate="G")
    assert provider.query_variant(variant)[0].allele_frequency is None


def test_rejects_unknown_contig_policy():
    with pytest.raises(SecondaryPopulationProviderError, match="contig_policy"):
        LocalTabixSecondaryPopulationProvider.from_execution_contract(contract(
            info_fields={"AF": "AF"},
            contig_policy="SILENT_ALIAS",
        ))


def test_rejects_remote_execution():
    from backend.app.domain.resource_source_contract import ResourceExecutionContract
    c = ResourceExecutionContract(
        provider_id="TOPMED", provider_version="1", access_method="API",
        endpoint="https://example.test", location=None, dataset="topmed",
        execution_scope="ORGANIZATION_MANAGED", toolchain={"info_fields": {"AF": "AF"}},
    )
    with pytest.raises(SecondaryPopulationProviderError, match="LOCAL/FILE"):
        LocalTabixSecondaryPopulationProvider.from_execution_contract(c)


def test_secondary_population_no_data_is_a_limitation_not_pipeline_failure():
    from backend.app.domain.workflow_decision import (
        OutcomeKind,
        WorkflowAction,
        decide_step_outcome,
    )

    decision = decide_step_outcome(
        "population",
        OutcomeKind.NO_DATA,
        code="SECONDARY_POPULATION_NO_DATA",
    )
    assert decision.action is WorkflowAction.CONTINUE_WITH_LIMITATION


def test_many_variants_are_read_in_one_go_whatever_the_chromosome_names(tmp_path):
    """One program start for each variant made a genome take days (N268)."""
    import shutil
    import subprocess

    if not shutil.which("bgzip") or not shutil.which("tabix"):
        pytest.skip("bgzip and tabix are not installed")
    plain = tmp_path / "own.vcf"
    plain.write_text("##fileformat=VCFv4.2\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n" "20\t100\t.\tA\tC,G\t.\t.\tAC=2,4;AN=100\n"
                     "20\t200\t.\tT\tG\t.\t.\tAC=300;AN=100\n" "MT\t10\t.\tT\tC\t.\t.\tAC=1;AN=50\n")
    subprocess.run(["bgzip", str(plain)], check=True)
    subprocess.run(["tabix", "-p", "vcf", f"{plain}.gz"], check=True)
    base = contract(info_fields={"AC": "AC", "AN": "AN"}, contig_policy="CHR_PREFIX", population_code="OWN_POPULATION", population_label="Own population")
    from dataclasses import replace
    provider = LocalTabixSecondaryPopulationProvider.from_execution_contract(replace(base, provider_id="INTERNAL_LAB_POPULATION", location=f"{plain}.gz"))
    v = lambda c, p, r, a: SimpleNamespace(chromosome=c, position=p, reference=r, alternate=a)  # noqa: E731
    found, unreadable, provenance = provider.query_many([v("chr20", 100, "A", "G"), v("chr20", 100, "A", "T"), v("chr20", 200, "T", "G"), v("chrM", 10, "T", "C"), v("chr1", 5, "A", "C")])
    assert {i: o.allele_frequency for i, o in found.items()} == {0: 0.04, 3: 0.02}
    assert len(unreadable) == 1 and "200" in unreadable[0]     # AC above AN: this record only, not the whole analysis
    assert provenance["query_outcome"] == "MATCHED"


def test_the_own_population_counts_only_in_a_rule_that_names_it():
    from backend.app.acmg.evaluators import evaluate_ba1_bs1, evaluate_pm2

    gnomad = {"population_level": "GROUP_MAXIMUM", "population_code": "GRPMAX", "availability": "AVAILABLE", "allele_frequency": 0.00001, "allele_count": 1, "allele_number": 100000}
    own = {"population_level": "SECONDARY", "population_code": "OWN_POPULATION", "availability": "AVAILABLE", "allele_frequency": 0.1, "allele_count": 600, "allele_number": 6000}
    ba1 = lambda **more: evaluate_ba1_bs1([gnomad, own], criterion="BA1", profile={"BA1": {"minimum_allele_frequency": 0.05, "minimum_allele_number": 2000, **more}})  # noqa: E731
    pm2 = lambda **more: evaluate_pm2([gnomad, own], profile={"PM2": {"max_allele_frequency": 0.0001, "minimum_allele_number": 2000, **more}})  # noqa: E731
    assert not ba1().applicable and pm2().applicable
    assert not ba1(population_level="GROUP_MAXIMUM").applicable
    named = {"population_level": "GROUP_MAXIMUM", "population_codes": ["GRPMAX", "OWN_POPULATION"]}
    assert ba1(**named).applicable and not pm2(**named).applicable


def test_common_at_home_and_rare_in_gnomad_is_said():
    from backend.app.review.service import _own_population_note

    row = lambda level, af: SimpleNamespace(population_level=level, allele_frequency=af, availability="AVAILABLE")  # noqa: E731
    assert "10.4%" in _own_population_note([row("GLOBAL", 0.00002), row("SECONDARY", 0.104)])[0]
    assert not _own_population_note([row("GLOBAL", 0.2), row("SECONDARY", 0.104)])
    assert not _own_population_note([row("GLOBAL", 0.00002), row("SECONDARY", 0.0001)]) and not _own_population_note([])
