"""Rule 4 for every other thing a laboratory sends or registers: each parser is fed generated odd inputs
(truncation, missing or extra columns, wrong types, empty, BOM/CRLF, non-UTF-8 bytes, wrong JSON shapes) and must
either accept them or refuse them with its own named error. Any other exception is a crash (an HTTP 500 for the
lab) and fails the test."""
from __future__ import annotations

import copy
import gzip
import json
import random

import pytest

from backend.app.adapters.evidence.omim import parse_phenotypes
from backend.app.adapters.phenotype.hpo_obo import HPOOboProvider, HPOOntologyError
from backend.app.domain.note_phenotypes import build_phrase_index, suggest_terms
from backend.app.integration import hl7v2
from backend.app.integration.service import OrderRejected, order_from_fhir_bundle
from backend.app.quality_coverage import CoverageFileError, parse_mosdepth_thresholds
from tests.test_hl7v2 import OML
from tests.test_hpo_obo_provider import OBO

CASES = 200

MOSDEPTH = (
    "#chrom\tstart\tend\tregion\t1X\t10X\t20X\t30X\n"
    "chr17\t43044294\t43044394\tBRCA1_exon24\t100\t100\t100\t90\n"
    "chr13\t32315507\t32315607\tBRCA2|exon1\t100\t90\t50\t10\n"
)
FHIR = {
    "resourceType": "Bundle", "type": "message",
    "entry": [
        {"resource": {"resourceType": "ServiceRequest", "id": "sr1",
                      "identifier": [{"type": {"coding": [{"code": "PLAC"}]}, "value": "ORD-1"}],
                      "code": {"coding": [{"system": "L", "code": "WES", "display": "Exome"}]},
                      "reasonCode": [{"text": "Delay", "coding": [{"code": "HP:0001263", "display": "GDD"}]}],
                      "requester": {"display": "Dr A"}}},
        {"resource": {"resourceType": "Patient", "identifier": [{"value": "MRN1"}],
                      "name": [{"family": "Doe", "given": ["Jane"]}], "gender": "female", "birthDate": "1990-01-01"}},
        {"resource": {"resourceType": "Specimen", "identifier": [{"value": "S1"}], "type": {"text": "Blood"},
                      "collection": {"collectedDateTime": "2026-12-01"}}},
    ],
}
ODD_VALUES = [None, "", 0, -1, 1.5, True, [], {}, "x" * 5000, ["a"], {"a": 1}, "\x00", "é", "HP:", "1990-13-45"]


def mutate_text(text: str, rng: random.Random) -> str:
    lines = text.replace("\r", "\n").split("\n")
    for _ in range(rng.randint(1, 4)):
        op = rng.randrange(10)
        i = rng.randrange(max(1, len(lines)))
        if op == 0 and lines:
            del lines[i]                                       # missing line
        elif op == 1:
            lines.insert(i, lines[i] if lines else "")          # duplicated line
        elif op == 2 and lines:
            sep = rng.choice(["\t", "|", " ", ":", ","])
            parts = lines[i].split(sep)
            if parts:
                del parts[rng.randrange(len(parts))]           # missing field
            lines[i] = sep.join(parts)
        elif op == 3 and lines:
            lines[i] = lines[i] + rng.choice(["\textra", "|extra", "^^^", " ! x", "\t"])
        elif op == 4 and lines:
            lines[i] = lines[i][: rng.randint(0, len(lines[i]))]  # truncated line
        elif op == 5 and lines:
            lines[i] = "".join(rng.choice("0123456789abcXYZ.-") if c.isdigit() else c for c in lines[i])
        elif op == 6:
            lines = lines[: rng.randint(0, len(lines))]         # truncated file
        elif op == 7 and lines:
            lines[i] = "﻿" + lines[i]
        elif op == 8 and lines:
            lines[i] = lines[i].replace("\t", "  ")             # tabs became spaces
        else:
            lines.insert(i, rng.choice(["", " ", "#", "\x00", "€€€", "x" * 3000]))
    return rng.choice(["\n", "\r\n", "\r"]).join(lines)


def mutate_json(value, rng: random.Random):
    value = copy.deepcopy(value)

    def walk(node, depth=0):
        if isinstance(node, dict) and node:
            key = rng.choice(list(node))
            if rng.random() < 0.4 or depth > 4:
                node[key] = rng.choice(ODD_VALUES) if rng.random() < 0.8 else node.pop(key, None)
            else:
                walk(node[key], depth + 1)
        elif isinstance(node, list) and node:
            i = rng.randrange(len(node))
            if rng.random() < 0.4 or depth > 4:
                node[i] = rng.choice(ODD_VALUES)
            else:
                walk(node[i], depth + 1)

    for _ in range(rng.randint(1, 3)):
        walk(value)
    return value


@pytest.mark.parametrize("seed", range(CASES))
def test_hl7_order_message(seed):
    rng = random.Random(seed)
    text = mutate_text(OML, rng)
    try:
        hl7v2.order_from_message(hl7v2.parse(text))
    except (hl7v2.HL7ParseError, OrderRejected):
        pass


@pytest.mark.parametrize("seed", range(CASES))
def test_fhir_order_bundle(seed):
    rng = random.Random(seed)
    try:
        order_from_fhir_bundle(mutate_json(FHIR, rng))
    except OrderRejected:
        pass


@pytest.mark.parametrize("seed", range(CASES))
def test_mosdepth_coverage_file(seed):
    rng = random.Random(seed)
    data = mutate_text(MOSDEPTH, rng).encode("utf-8", "surrogatepass")
    if rng.random() < 0.3:
        data = gzip.compress(data)
    if rng.random() < 0.1:
        data = data[: rng.randint(0, len(data))]               # broken gzip / partial upload
    try:
        parse_mosdepth_thresholds(data, min_depth=rng.choice([10, 20, 30, 50]))
    except CoverageFileError:
        pass


@pytest.mark.parametrize("seed", range(CASES))
def test_hpo_ontology_release(seed):
    try:
        HPOOboProvider._parse_text(mutate_text(OBO, random.Random(seed)))
    except HPOOntologyError:
        pass


@pytest.mark.parametrize("seed", range(CASES))
def test_omim_phenotype_field(seed):
    rng = random.Random(seed)
    text = mutate_text("Breast-ovarian cancer, familial, 1, 604370 (3), Autosomal dominant; "
                       "{Pancreatic cancer, susceptibility to, 4}, 614320 (3)", rng)
    parse_phenotypes(text)                                     # free text: must never raise


@pytest.mark.parametrize("seed", range(CASES))
def test_clinical_note_to_hpo(seed):
    rng = random.Random(seed)
    from types import SimpleNamespace as T

    index = build_phrase_index({
        "HP:0001250": T(term_id="HP:0001250", label="Seizure", synonyms=("Epileptic seizures",), obsolete=False),
        "HP:0001263": T(term_id="HP:0001263", label="Global developmental delay", synonyms=(), obsolete=False),
    })
    note = mutate_text("Patient has seizures and global developmental delay since infancy.", rng)
    suggest_terms(note, index)                                 # free text: must never raise


@pytest.mark.parametrize("seed", range(CASES))
def test_omim_genemap2_release_file(tmp_path, seed):
    """A lab registers its licensed OMIM genemap2 file: a damaged release is refused by name, never a crash."""
    from pathlib import Path
    from types import SimpleNamespace

    from backend.app.adapters.evidence.omim import OMIMGeneMap2Provider, OMIMProviderError

    source = (Path(__file__).resolve().parents[1] / "fixtures" / "licensed" / "genemap2.fixture.txt").read_text()
    path = tmp_path / "genemap2.txt"
    path.write_text(mutate_text(source, random.Random(seed)), encoding="utf-8")
    contract = SimpleNamespace(provider_id="OMIM", provider_version="genemap2", access_method="LOCAL",
                               location=str(path), toolchain={})
    try:
        provider = OMIMGeneMap2Provider.from_execution_contract(contract)
        provider.structure_summary()
        provider.query_gene(gene="BRCA2")
    except OMIMProviderError:
        pass


@pytest.mark.parametrize("seed", range(CASES))
def test_hpo_annotation_release_file(tmp_path, seed):
    import hashlib

    from backend.app.adapters.phenotype.hpoa import HPOAError, HPOAProvider
    from tests.test_hpoa_provider import HEADER

    content = ("#version: 2026-09-02\n#hpo-version: http://purl.obolibrary.org/obo/hp/releases/2026-09-01/hp.json\n"
               + HEADER + "MONDO:0000001\tExample disorder\t\tHP:0001250\tPMID:123\tPCS\t\t\t\t\tP\tHPO:curator[2026-01-01]\n")
    path = tmp_path / "phenotype.hpoa"
    path.write_text(mutate_text(content, random.Random(seed)), encoding="utf-8")
    try:
        HPOAProvider(path, expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                     expected_release="2026-09-02", expected_hpo_release="2026-09-01").query_disease("MONDO:0000001")
    except HPOAError:
        pass
