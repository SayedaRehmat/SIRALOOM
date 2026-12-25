"""Rule 4 for the data sources an analysis reads per variant (gnomAD, VEP output, Exomiser results).

A real release can contain a record SIRALOOM has never seen: a new INFO layout, a missing value, a truncated line.
Each source parser is fed generated odd records and must either read them or refuse them with its own named
error. Any other exception would stop a whole genome on one record and fails the test.
"""
from __future__ import annotations

import json
import random

import pytest

from backend.app.adapters.annotation.vep import VEPProviderError, plugin_predictions
from backend.app.adapters.phenotype.exomiser import ExomiserError, parse_gene_results, parse_gene_tsv
from backend.app.adapters.population.gnomad import GnomADProviderError, LocalGnomADTabixProvider
from backend.app.domain.schemas import CanonicalVariant
from tests.conformance.test_intake_fuzz import mutate_json, mutate_text

CASES = 300

GNOMAD_LINE = (
    "chr20\t30088928\t.\tC\tG\t.\tPASS\tAC_joint=602;AN_joint=1996;AF_joint=0.301603;grpmax_joint=amr;"
    "fafmax_faf95_max_joint=0.28077;fafmax_faf95_max_gen_anc_joint=afr;nhomalt_joint=0;AN_joint_afr=1882;"
    "AN_joint_amr=64;AN_joint_eas=0;AC_joint_mid=0;AF_joint_mid=0;AN_joint_mid=2;nhomalt_joint_mid=0;"
    "AN_joint_nfe=22;AN_joint_sas=0;AC_grpmax_joint=22;AF_grpmax_joint=0.34375;AN_grpmax_joint=64;"
    "nhomalt_grpmax_joint=0"
)
VARIANT = CanonicalVariant(genome_build="GRCh38", chromosome="chr20", position=30088928, reference="C", alternate="G")


def _gnomad() -> LocalGnomADTabixProvider:
    return LocalGnomADTabixProvider("/data/gnomad.vcf.gz", field_suffix="_joint")


def test_gnomad_reference_record_is_read():
    observations = _gnomad()._observations(VARIANT, "chr20:30088928-30088928", GNOMAD_LINE + "\n")
    assert observations


@pytest.mark.parametrize("seed", range(CASES))
def test_gnomad_record(seed):
    rng = random.Random(seed)
    line = mutate_text(GNOMAD_LINE.replace(";", "\n"), rng).replace("\r\n", ";").replace("\n", ";").replace("\r", ";")
    try:
        _gnomad()._observations(VARIANT, "chr20:30088928-30088928", line + "\n")
    except GnomADProviderError:
        pass


VEP_TRANSCRIPT = {"transcript_id": "ENST00000373973.7", "gene_symbol": "CNBD2", "consequence_terms": ["missense_variant"],
                  "revel": 0.71, "am_pathogenicity": 0.88, "am_class": "likely_pathogenic",
                  "spliceai": {"DS_AG": 0.01, "DS_AL": 0.0, "DS_DG": 0.02, "DS_DL": 0.0}}
PLUGINS = [{"name": "REVEL"}, {"name": "AlphaMissense"}, {"name": "SpliceAI"}, {"name": "NMD"}]


@pytest.mark.parametrize("seed", range(CASES))
def test_vep_plugin_values(seed):
    transcript = mutate_json(VEP_TRANSCRIPT, random.Random(seed))
    try:
        plugin_predictions(transcript, PLUGINS)
    except VEPProviderError:
        pass


EXOMISER_TSV = (
    "#RANK\tID\tGENE_SYMBOL\tENTREZ_GENE_ID\tMOI\tP-VALUE\tEXOMISER_GENE_COMBINED_SCORE\tEXOMISER_GENE_PHENO_SCORE\t"
    "EXOMISER_GENE_VARIANT_SCORE\tEXOMISER_VARIANT_SCORE\tCONTRIBUTING_VARIANT\tWHITELIST_VARIANT\tVCF_ID\tRS_ID\t"
    "CONTIG\tSTART\tEND\tREF\tALT\tCHANGE_LENGTH\tQUAL\tFILTER\tGENOTYPE\tFUNCTIONAL_CLASS\tHGVS\tEXOMISER_ACMG_CLASSIFICATION\n"
    "1\tADAMTSL2_AR\tADAMTSL2\t9719\tAR\t0.0\t0.99\t0.95\t1.0\t1.0\t1\t0\t\t\t9\t133533000\t133533000\tC\tT\t0\t50\tPASS\t0/1\t"
    "missense_variant\tADAMTSL2:ENST00000354484.9:c.100C>T:p.(Arg34Cys)\tUNCERTAIN_SIGNIFICANCE\n"
)


@pytest.mark.parametrize("seed", range(CASES))
def test_exomiser_gene_results(seed):
    text = mutate_text(EXOMISER_TSV, random.Random(seed))
    for parser in (parse_gene_tsv, parse_gene_results):
        try:
            parser(text.splitlines())
        except ExomiserError:
            pass


def test_unreadable_gnomad_record_is_set_aside_not_fatal():
    """A record whose values break the parser gives the variant a SOURCE_ERROR observation (review), not a crash."""
    broken = GNOMAD_LINE.replace("AN_joint=1996", "AN_joint=-5")
    provider = _gnomad()
    try:
        provider._observations(VARIANT, "r", broken + "\n")
        pytest.skip("this mutation is readable")
    except GnomADProviderError:
        pass
    observations = provider._observations_or_set_aside(VARIANT, "r", broken + "\n")
    assert [o.availability for o in observations] == ["SOURCE_ERROR"]
    assert observations[0].quality_status == "SOURCE_RECORD_UNREADABLE"
    assert observations[0].request_metadata["error"]


def test_frequency_criteria_treat_a_set_aside_record_as_missing_data():
    from backend.app.acmg.evaluators import evaluate_ba1_bs1, evaluate_pm2

    obs = [{"population_level": "GLOBAL", "population_code": "GLOBAL", "availability": "SOURCE_ERROR",
            "quality_status": "SOURCE_RECORD_UNREADABLE", "allele_count": None, "allele_number": None,
            "allele_frequency": None}]
    pm2 = evaluate_pm2(obs, profile={"PM2": {"max_allele_frequency": 0.0001, "minimum_allele_number": 2000}})
    assert pm2.status != "PROPOSED"
    ba1 = evaluate_ba1_bs1(obs, criterion="BA1", profile={"BA1": {"minimum_allele_frequency": 0.05, "minimum_allele_number": 2000}})
    assert ba1.status != "PROPOSED"
