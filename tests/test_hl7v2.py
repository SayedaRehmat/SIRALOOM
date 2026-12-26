"""HL7 v2 order intake (OML^O21 / ORM^O01), acknowledgements and ORU^R01 results."""
import base64
from types import SimpleNamespace
from uuid import uuid4

import pytest

from backend.app.integration import hl7v2

OML = "\r".join([
    "MSH|^~\\&|LIMS|GENLAB|SIRALOOM|GENLAB|20261215090000||OML^O21^OML_O21|MSG00042|P|2.5.1",
    "PID|1||MRN123^^^HOSP^MR||Doe^Jane||19900402|F",
    "ORC|NW|ORD-7781|||||||20261215",
    hl7v2._segment("OBR", {1: "1", 2: "ORD-7781", 4: "WES-TRIO^Exome trio^L", 16: "1234^Smith^Anna",
                           31: "^Global developmental delay"}),
    "DG1|1||Q87.1^Congenital malformation syndrome^I10",
    "OBX|1|CWE|8116-6^Phenotype^LN||HP:0001263^Global developmental delay^HPO",
    "OBX|2|CWE|8116-6^Phenotype^LN||HP:0001250^Seizure^HPO",
    hl7v2._segment("SPM", {1: "1", 2: "SPC-55", 4: "BLD^Whole blood^HL70487", 17: "20261214"}),
]) + "\r"


def test_parse_order_message():
    message = hl7v2.parse("\x0b" + OML + "\x1c\r")
    order = hl7v2.order_from_message(message)
    assert message.message_type == "OML^O21" and message.control_id == "MSG00042"
    assert order["placer_order_number"] == "ORD-7781"
    assert order["test"] == {"code": "WES-TRIO", "text": "Exome trio", "system": "L"}
    assert order["patient"]["identifier"] == "MRN123" and order["patient"]["date_of_birth"] == "1990-04-02"
    assert order["patient"]["sex"] == "FEMALE" and order["patient"]["family_name"] == "Doe"
    assert order["specimen"] == {"identifier": "SPC-55", "type": "Whole blood", "collected_at": "20261214"}
    assert [p["hpo_id"] for p in order["phenotypes"]] == ["HP:0001263", "HP:0001250"]
    assert order["diagnoses"][0]["code"] == "Q87.1"
    assert order["clinical_indication"] == "Global developmental delay"
    assert order["ordering_provider"] == "Anna Smith"


def test_newline_separated_message_and_escapes():
    text = OML.replace("\r", "\n").replace("Doe^Jane", "O\\F\\Brien^Jane")
    order = hl7v2.order_from_message(hl7v2.parse(text))
    assert order["patient"]["family_name"] == "O|Brien"


@pytest.mark.parametrize("bad, reason", [
    ("PID|1||x", "MSH"),
    (OML.replace("|MSG00042|", "||"), "control ID"),
    (OML.replace("ORD-7781", ""), "placer order number"),
    (OML.replace("WES-TRIO^Exome trio^L", ""), "test code"),
    (OML.replace("OML^O21^OML_O21", "ADT^A01"), "Unsupported message type"),
])
def test_order_errors_are_named(bad, reason):
    with pytest.raises(hl7v2.HL7ParseError, match=reason):
        hl7v2.order_from_message(hl7v2.parse(bad))


def test_acknowledgement_codes():
    message = hl7v2.parse(OML)
    ack = hl7v2.acknowledgement(message, code="AA", control_id="ACK1")
    parsed = hl7v2.parse(ack)
    assert parsed.first("MSA").field(1) == "AA" and parsed.first("MSA").field(2) == "MSG00042"
    assert parsed.first("MSH").field(5) == "LIMS"
    error = hl7v2.parse(hl7v2.acknowledgement(message, code="AE", text="Unknown test code", control_id="ACK2"))
    assert error.first("MSA").field(1) == "AE" and error.first("ERR") is not None


def _content():
    return {
        "final_result": {"reportable_findings_count": 1},
        "findings": [
            {"gene": "GDF5", "hgvs": {"c_mane_refseq": "NM_000557.5:c.1415C>A", "protein": "p.Ser472Tyr"},
             "genomic": {"build": "GRCh38", "chromosome": "chr20", "position": 35434000, "reference": "C",
                         "alternate": "A"},
             "genotype": {"zygosity": "HETEROZYGOUS"}, "classification": "Likely pathogenic",
             "reportability": {"disposition": "REPORT"}},
            {"gene": "X", "reportability": {"disposition": "DO_NOT_REPORT"}},
        ],
    }


def test_result_message_from_signed_report():
    order = hl7v2.order_from_message(hl7v2.parse(OML))
    report = SimpleNamespace(id=uuid4(), status="FINAL", supersedes_report_id=None, approved_at=None)
    text = hl7v2.result_message(report=report, content=_content(), order=order, control_id="R1",
                                pdf_bytes=b"%PDF-1.7 test")
    message = hl7v2.parse(text)
    assert message.message_type == "ORU^R01"
    assert message.first("ORC").field(2) == "ORD-7781"
    obx = message.all("OBX")
    values = {seg.field(3).split("^")[0]: seg.field(5) for seg in obx}
    assert values["48018-6"] == "GDF5"
    assert values["53037-8"] == "Likely pathogenic"
    assert values["81252-9"] == "GRCh38:chr20:35434000:C>A"
    assert base64.b64decode(values["51969-4"].split("^")[-1]) == b"%PDF-1.7 test"
    assert all(seg.field(11) == "F" for seg in obx)
    assert sum(1 for seg in obx if seg.field(3).startswith("48018-6")) == 1   # unreported finding left out


def test_amended_report_is_sent_as_corrected():
    order = hl7v2.order_from_message(hl7v2.parse(OML))
    report = SimpleNamespace(id=uuid4(), status="FINAL", supersedes_report_id=uuid4(), approved_at=None)
    message = hl7v2.parse(hl7v2.result_message(report=report, content=_content(), order=order, control_id="R2"))
    assert message.first("OBR").field(25) == "C"


def test_draft_report_is_never_sent():
    with pytest.raises(ValueError):
        hl7v2.result_message(report=SimpleNamespace(id=uuid4(), status="DRAFT"), content={}, order={},
                             control_id="R3")


def test_a_correction_replaces_the_first_result_and_a_test_order_gets_a_test_result():
    order = {**hl7v2.order_from_message(hl7v2.parse(OML)), "processing_id": "T"}
    case_id = uuid4()
    sent = [hl7v2.parse(hl7v2.result_message(report=SimpleNamespace(id=uuid4(), case_id=case_id, status="FINAL", supersedes_report_id=old, approved_at=None),
                                             content=_content(), order=order, control_id="R")) for old in (None, uuid4())]
    assert sent[0].first("OBR").field(3) == sent[1].first("OBR").field(3) == str(case_id)
    assert [m.first("OBR").field(25) for m in sent] == ["F", "C"]
    assert sent[0].first("MSH").field(11) == "T"


def test_the_medical_record_number_is_taken_from_several_patient_numbers():
    text = OML.replace("MRN123^^^HOSP^MR", "999-1^^^SSA^SS~MRN123^^^HOSP^MR")
    assert hl7v2.order_from_message(hl7v2.parse(text))["patient"]["identifier"] == "MRN123"
