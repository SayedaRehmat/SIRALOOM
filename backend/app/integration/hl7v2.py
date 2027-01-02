"""HL7 version 2 messages exchanged with a laboratory's LIMS or hospital interface engine.

Laboratories receive test orders and return results as HL7 v2 (ER7 pipe-delimited) messages, usually
through an interface engine (Mirth/NextGen Connect, Rhapsody, Cloverleaf):

* inbound order: ``OML^O21`` (laboratory order) or ``ORM^O01`` (general order), answered with an
  ``ACK`` whose MSA-1 is AA (accepted), AE (application error) or AR (rejected);
* outbound result: ``ORU^R01`` with the overall interpretation, one OBX group per reported variant
  coded with the LOINC terms of the HL7 genomics guidance (as in the FHIR export), and the signed PDF
  as an encapsulated-data (ED) OBX.

This module only parses and builds messages; it has no database or network access.
"""
from __future__ import annotations

import base64
import codecs
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

SEGMENT_SEPARATOR = "\r"
DEFAULT_ENCODING = "^~\\&"
ORDER_MESSAGE_TYPES = frozenset({"OML^O21", "ORM^O01"})


# The answers of LOINC for 53034-5 and 53037-8, so that the hospital's system stores a value and not only our word.
LOINC_ZYGOSITY = {"HETEROZYGOUS": ("LA6706-1", "Heterozygous"), "MULTIPLE_ALTERNATE_ALLELES": ("LA6706-1", "Heterozygous"),
                  "HOMOZYGOUS_ALTERNATE": ("LA6705-3", "Homozygous"), "HOMOZYGOUS": ("LA6705-3", "Homozygous"),
                  "HAPLOID_ALTERNATE": ("LA6707-9", "Hemizygous"), "HEMIZYGOUS": ("LA6707-9", "Hemizygous")}
LOINC_CLASS = {"PATHOGENIC": ("LA6668-3", "Pathogenic"), "LIKELY_PATHOGENIC": ("LA26332-9", "Likely pathogenic"),
               "VUS": ("LA26333-7", "Uncertain significance"), "LIKELY_BENIGN": ("LA26334-5", "Likely benign"), "BENIGN": ("LA6675-8", "Benign")}


# ORC-1 codes that withdraw an order: cancel request, cancelled, discontinue request, discontinued.
CANCEL_ORDER_CONTROLS = frozenset({"CA", "OC", "DC", "OD"})


class HL7ParseError(ValueError):
    """The message is not well-formed HL7 v2; it is answered with an AR acknowledgement."""


@dataclass
class Segment:
    name: str
    fields: list[str]

    def field(self, number: int) -> str:
        """HL7 field number as in the standard; for MSH, fields[1] holds the separator (MSH-1)."""
        return self.fields[number] if 0 < number < len(self.fields) else ""


@dataclass
class Message:
    segments: list[Segment]
    component: str = "^"
    repetition: str = "~"
    escape: str = "\\"
    subcomponent: str = "&"
    raw: str = field(default="", repr=False)

    def first(self, name: str) -> Segment | None:
        return next((s for s in self.segments if s.name == name), None)

    def all(self, name: str) -> list[Segment]:
        return [s for s in self.segments if s.name == name]

    def components(self, value: str) -> list[str]:
        return [self.unescape(part) for part in value.split(self.component)]

    def component_of(self, segment: Segment | None, number: int, component: int = 1) -> str:
        if segment is None:
            return ""
        first_repetition = segment.field(number).split(self.repetition)[0]
        parts = first_repetition.split(self.component)
        return self.unescape(parts[component - 1]) if len(parts) >= component else ""

    def unescape(self, value: str) -> str:
        """One pass from left to right, so that an escaped escape character starts nothing new. \\Xhh..\\ holds letters as bytes."""
        e = self.escape
        if not e or e not in value:
            return value
        marks = {"F": "|", "S": self.component, "R": self.repetition, "T": self.subcomponent, "E": e, ".br": " "}

        def meant(match: re.Match[str]) -> str:
            code = match[1]
            if code[:1] != "X":
                return marks.get(code, match[0])
            try:
                return bytes.fromhex(code[1:]).decode("utf-8")
            except ValueError:
                return match[0]

        x = re.escape(e)
        return re.sub(rf"{x}([^{x}]*){x}", meant, value)

    @property
    def message_type(self) -> str:
        msh = self.first("MSH")
        parts = (msh.field(9) if msh else "").split(self.component)
        return "^".join(parts[:2])

    @property
    def control_id(self) -> str:
        msh = self.first("MSH")
        return msh.field(10) if msh else ""


def parse(text: str) -> Message:
    """Parse an ER7 message; MLLP framing characters and either line ending are tolerated."""
    if not isinstance(text, str):
        raise HL7ParseError("HL7 message must be text")
    cleaned = text.strip("\x0b\x1c\r\n ")
    lines = [line for line in cleaned.replace("\r\n", "\r").replace("\n", "\r").split("\r") if line.strip()]
    if not lines or not lines[0].startswith("MSH") or len(lines[0]) < 8:
        raise HL7ParseError("HL7 message must start with an MSH segment")
    separator = lines[0][3]
    encoding = lines[0][4:8]
    if len(set(encoding + separator)) != 5:
        raise HL7ParseError("MSH-2 encoding characters are invalid")
    component, repetition, escape, subcomponent = encoding
    segments = []
    for line in lines:
        name = line[:3]
        if not name.isalnum() or (len(line) > 3 and line[3] != separator):
            raise HL7ParseError(f"Malformed segment: {line[:20]!r}")
        if name == "MSH":
            # MSH-1 is the field separator itself and MSH-2 the encoding characters.
            fields = ["MSH", separator, *line[4:].split(separator)]
            fields[2] = encoding
        else:
            fields = line.split(separator)
        segments.append(Segment(name, fields))
    message = Message(segments, component, repetition, escape, subcomponent, raw=text)
    if not message.control_id:
        raise HL7ParseError("MSH-10 message control ID is required")
    if not message.message_type:
        raise HL7ParseError("MSH-9 message type is required")
    return message


def _codec(charset: str) -> str | None:
    """The Python codec for an MSH-18 character set (HL7 table 0211), or None when it names none we know."""
    name = charset.split("~")[0].strip().upper()
    if name in {"", "ASCII", "UNICODE", "UNICODE UTF-8", "UTF-8", "UTF8"}:
        return "utf-8"
    if name.startswith("8859/"):
        name = "ISO-8859-" + name[5:]
    try:
        return codecs.lookup(name).name
    except LookupError:
        return None


def control_id_of(data: bytes) -> str:
    """MSH-10 of a message that cannot be read otherwise, so that the refusal names it."""
    header = data.strip(b"\x0b\r\n ").split(b"\r")[0].split(b"\n")[0].decode("latin-1")
    fields = header.split(header[3]) if len(header) > 3 and header.startswith("MSH") else []
    return fields[9] if len(fields) > 9 else ""


def decode(data: bytes) -> tuple[str, str]:
    """The text of a received message and the character set it was written in.

    A name must never be stored with damaged letters: bytes that fit neither UTF-8 nor the character set
    the message names in MSH-18 are refused. UTF-8 is tried first because interface engines often convert
    a message to UTF-8 and leave MSH-18 as it was; text of another character set is practically never valid UTF-8.
    """
    if b"\x00" in data:   # UTF-16, or damaged on the way; the database cannot store it
        raise HL7ParseError("The message holds NUL characters; send it as UTF-8 text")
    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    header = data.strip(b"\x0b\r\n ").split(b"\r")[0].split(b"\n")[0].decode("latin-1")
    fields = header.split(header[3]) if len(header) > 3 else []
    charset = fields[17] if len(fields) > 17 else ""
    codec = _codec(charset)
    if codec is None or codec == "utf-8":
        raise HL7ParseError(f"The letters of this message cannot be read (MSH-18 character set: {charset or 'not given'}); "
                            "send UTF-8, or name the character set in MSH-18")
    try:
        return data.decode(codec), codec
    except UnicodeDecodeError as exc:
        raise HL7ParseError(f"The message is not written in the character set of MSH-18 ({charset})") from exc


def escape(value: Any) -> str:
    """Escape HL7 delimiters in free text (HL7 v2 section 2.7)."""
    text = "" if value is None else str(value)
    return (text.replace("\\", "\\E\\").replace("|", "\\F\\").replace("^", "\\S\\")
            .replace("~", "\\R\\").replace("&", "\\T\\").replace("\r", " ").replace("\n", " "))


def timestamp(moment: datetime | None = None) -> str:
    return (moment or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime("%Y%m%d%H%M%S+0000")


def _msh(*, sending_app: str, sending_facility: str, receiving_app: str, receiving_facility: str,
         message_type: str, control_id: str, version: str = "2.5.1", processing: str = "P") -> str:
    return "|".join(["MSH", DEFAULT_ENCODING, escape(sending_app), escape(sending_facility),
                     escape(receiving_app), escape(receiving_facility), timestamp(), "",
                     message_type, escape(control_id), processing, version, *[""] * 5, "UNICODE UTF-8"])


def acknowledgement(message: Message | None, *, code: str, text: str = "", control_id: str,
                    raw_control_id: str = "") -> str:
    """ACK for an inbound message: AA accepted, AE application error, AR rejected."""
    if code not in {"AA", "AE", "AR"}:
        raise ValueError("acknowledgement code must be AA, AE or AR")
    msh = message.first("MSH") if message else None
    sender_app = msh.field(3) if msh else ""
    sender_facility = msh.field(4) if msh else ""
    receiver_app = msh.field(5) if msh else "SIRALOOM"
    receiver_facility = msh.field(6) if msh else ""
    trigger = (message.message_type.split("^")[1] if message and "^" in message.message_type else "")
    lines = [
        _msh(sending_app=receiver_app or "SIRALOOM", sending_facility=receiver_facility,
             receiving_app=sender_app, receiving_facility=sender_facility,
             message_type=f"ACK^{trigger}^ACK" if trigger else "ACK", control_id=control_id,
             processing=(msh.field(11) if msh else "") or "P"),   # a test message (T) gets a test answer
        "|".join(["MSA", code, escape(message.control_id if message else raw_control_id), escape(text[:200])]),
    ]
    if code != "AA" and text:
        lines.append("|".join(["ERR", "", "", "", "E", "", "", "", escape(text[:200])]))
    return SEGMENT_SEPARATOR.join(lines) + SEGMENT_SEPARATOR


def birth_date(value: str) -> str | None:
    """PID-7 as YYYY-MM-DD, or None when only a year or month is given. A date that does not exist is refused."""
    digits = value.strip()[:8]
    if len(digits) < 8:
        return None
    try:
        return datetime.strptime(digits, "%Y%m%d").date().isoformat()
    except ValueError as exc:
        raise HL7ParseError(f"PID-7 birth date {value!r} is not a date") from exc


def order_from_message(message: Message) -> dict[str, Any]:
    """The laboratory order carried by an OML^O21 / ORM^O01 message, in SIRALOOM's order shape.

    Raises HL7ParseError when a field the laboratory needs to accession the order is missing.
    """
    if message.message_type not in ORDER_MESSAGE_TYPES:
        raise HL7ParseError(f"Unsupported message type {message.message_type}; expected OML^O21 or ORM^O01")
    msh, pid, orc, obr = (message.first(name) for name in ("MSH", "PID", "ORC", "OBR"))
    control = (message.component_of(orc, 1) or "NW").upper()
    cancels = control in CANCEL_ORDER_CONTROLS
    if pid is None or (obr is None and not cancels):   # a cancellation may name the order in ORC alone
        raise HL7ParseError("An order needs PID and OBR segments")
    # Only one order fits one case: a second one in the same message must never be dropped without a word.
    orders = {message.component_of(s, 2) for name in ("ORC", "OBR") for s in message.all(name)} - {""}
    tests = {message.component_of(s, 4) for s in message.all("OBR")} - {""}
    if len(message.all("PID")) > 1 or len(orders) > 1 or len(tests) > 1:
        raise HL7ParseError("This message holds more than one order; send one message for each order")
    placer = message.component_of(orc, 2) or message.component_of(obr, 2)
    if not placer:
        raise HL7ParseError("ORC-2 or OBR-2 placer order number is required")
    # PID-3 may hold several numbers; the medical record number (type MR) is the one of the laboratory's case.
    numbers = [[message.unescape(p) for p in part.split(message.component)] for part in pid.field(3).split(message.repetition)]
    number = next((n for n in numbers if len(n) > 4 and n[4].upper() == "MR" and n[0]), numbers[0])
    patient_id = number[0]
    if not patient_id:
        raise HL7ParseError("PID-3 patient identifier is required")
    test_code = message.component_of(obr, 4, 1)
    if not test_code and not cancels:
        raise HL7ParseError("OBR-4 universal service identifier (test code) is required")
    birth_sent = message.component_of(pid, 7)
    birth, notes = birth_date(birth_sent), []
    if birth_sent and birth is None:   # HL7 allows a year or a month alone; the case needs the full date
        notes.append(f"birth date {birth_sent!r} is incomplete and was not taken; enter it in the case")
    spm = message.first("SPM")
    indication = message.component_of(obr, 31, 2) or message.component_of(obr, 31, 1)
    diagnoses = [
        {"code": message.component_of(dg1, 3, 1), "text": message.component_of(dg1, 3, 2),
         "system": message.component_of(dg1, 3, 3)}
        for dg1 in message.all("DG1") if message.component_of(dg1, 3, 1)
    ]
    phenotypes = []
    for obx in message.all("OBX"):
        code, text, system = (message.component_of(obx, 5, i) for i in (1, 2, 3))
        if code.upper().startswith("HP:") or system.upper() in {"HPO", "HP"}:
            phenotypes.append({"hpo_id": code, "label": text})
    return {
        "message_control_id": message.control_id,
        "message_type": message.message_type,
        "sending_application": msh.field(3) if msh else "",
        "sending_facility": msh.field(4) if msh else "",
        "placer_order_number": placer,
        "filler_order_number": message.component_of(orc, 3) or message.component_of(obr, 3),
        "order_control": control,
        "notes": notes,
        "processing_id": message.component_of(msh, 11) if msh else "",
        "cancel_reason": message.component_of(orc, 16, 2) or message.component_of(orc, 16, 1),
        # HL7 v2.5.1: TQ1-9 priority, before that ORC-7.6 / OBR-27.6, and OBR-5 (S = stat, A = as soon as possible).
        "priority": next((p for p in (message.component_of(message.first("TQ1"), 9), message.component_of(orc, 7, 6),
                                      message.component_of(obr, 27, 6), message.component_of(obr, 5)) if p), ""),
        "test": {"code": test_code, "text": message.component_of(obr, 4, 2),
                 "system": message.component_of(obr, 4, 3)},
        "patient": {
            "identifier": patient_id,
            "identifier_authority": number[3] if len(number) > 3 else "",
            "family_name": message.component_of(pid, 5, 1),
            "given_name": message.component_of(pid, 5, 2),
            "date_of_birth": birth,
            "sex": {"M": "MALE", "F": "FEMALE", "U": "UNKNOWN", "O": "OTHER", "A": "OTHER", "N": "UNKNOWN"}.get(
                message.component_of(pid, 8).upper()),
        },
        "specimen": {
            "identifier": message.component_of(spm, 2, 1) if spm else "",
            "type": (message.component_of(spm, 4, 2) or message.component_of(spm, 4, 1)) if spm else "",
            "collected_at": message.component_of(spm, 17) if spm else "",
        },
        "ordering_provider": " ".join(p for p in (message.component_of(obr, 16, 3), message.component_of(obr, 16, 2)) if p),
        "clinical_indication": indication,
        "diagnoses": diagnoses,
        "phenotypes": phenotypes,
    }


def _obx(set_id: int, value_type: str, code: str, display: str, value: str, sub_id: str = "",
         status: str = "F") -> str:
    return "|".join(["OBX", str(set_id), value_type, f"{code}^{escape(display)}^LN", sub_id, value,
                     "", "", "", "", "", status])


def _answer(set_id: int, code: str, display: str, value: Any, group: int, status: str) -> str:
    """A text, or the code and name of a LOINC answer."""
    if isinstance(value, tuple):
        return _obx(set_id, "CWE", code, display, f"{value[0]}^{escape(value[1])}^LN", sub_id=str(group), status=status)
    return _obx(set_id, "ST", code, display, escape(value), sub_id=str(group), status=status)


def result_message(*, report: Any, content: dict[str, Any], order: dict[str, Any], control_id: str,
                   pdf_bytes: bytes | None = None, receiving_application: str = "",
                   receiving_facility: str = "") -> str:
    """ORU^R01 for a signed report: interpretation, one OBX group per reported variant, the PDF.

    An amended report (it supersedes an earlier one) is sent with result status C (corrected).
    """
    if str(getattr(report, "status", "")) != "FINAL":
        raise ValueError("Only signed-out (FINAL) reports are sent as results")
    status = "C" if getattr(report, "supersedes_report_id", None) or content.get("revision") else "F"
    # The laboratory's number of the order. It stays the same on a corrected report: with another number the hospital
    # system files the correction beside the old result instead of replacing it.
    filler = order.get("filler_order_number") or str(getattr(report, "case_id", None) or report.id)
    patient = order.get("patient") or {}
    test = order.get("test") or {}
    lines = [
        _msh(sending_app="SIRALOOM", sending_facility=order.get("receiving_facility") or "",
             receiving_app=receiving_application or order.get("sending_application") or "",
             receiving_facility=receiving_facility or order.get("sending_facility") or "",
             message_type="ORU^R01^ORU_R01", control_id=control_id,
             processing=order.get("processing_id") or "P"),   # the result of a test order is a test message
        "|".join(["PID", "1", "", f"{escape(patient.get('identifier'))}^^^{escape(patient.get('identifier_authority'))}",
                  "", f"{escape(patient.get('family_name'))}^{escape(patient.get('given_name'))}", "",
                  (patient.get("date_of_birth") or "").replace("-", ""),
                  {"MALE": "M", "FEMALE": "F"}.get(str(patient.get("sex") or "").upper(), "U")]),
        "|".join(["ORC", "RE", escape(order.get("placer_order_number")), escape(filler)]),
        _segment("OBR", {
            1: "1", 2: escape(order.get("placer_order_number")), 3: escape(filler),
            4: f"{escape(test.get('code'))}^{escape(test.get('text'))}^{escape(test.get('system'))}",
            22: timestamp(getattr(report, "approved_at", None)), 25: status,
        }),
    ]
    set_id = 1
    from backend.app.reporting.service import _result_statement, reported_secondary, result_summary

    secondary = reported_secondary(content)
    nothing = not int((content.get("final_result") or {}).get("reportable_findings_count") or 0) and not secondary
    summary = result_summary(content) + (f". {_result_statement(content.get('final_result') or {})}" if nothing else "")
    if summary:
        lines.append(_obx(set_id, "TX", "51968-6", "Discrete variation analysis overall interpretation",
                          escape(summary), status=status))
        set_id += 1
    group = 0
    for finding in content.get("findings") or []:
        if (finding.get("reportability") or {}).get("disposition") != "REPORT":
            continue
        group += 1
        hgvs = finding.get("hgvs") or {}
        genotype = finding.get("genotype") or {}
        genomic = finding.get("genomic") or {}
        rows = [
            ("48018-6", "Gene studied [ID]", finding.get("gene")),
            ("48004-6", "DNA change (c.HGVS)", hgvs.get("c_mane_refseq") or hgvs.get("coding") or hgvs.get("c")),
            ("48005-3", "Amino acid change (pHGVS)", hgvs.get("protein") or hgvs.get("p_change") or hgvs.get("p")),
            ("81252-9", "Discrete genetic variant",
             f"{genomic.get('build')}:{genomic.get('chromosome')}:{genomic.get('position')}:"
             f"{genomic.get('reference')}>{genomic.get('alternate')}" if genomic.get("position") else None),
            ("53034-5", "Allelic state", LOINC_ZYGOSITY.get(str(genotype.get("zygosity") or finding.get("zygosity")), None)),
            ("53037-8", "Genetic variation clinical significance [Imp]", LOINC_CLASS.get(str(finding.get("classification")), finding.get("classification"))),
        ]
        for code, display, value in rows:
            if value:
                lines.append(_answer(set_id, code, display, value, group, status))
                set_id += 1
    for row in secondary:
        group += 1
        for code, display, value in (
                ("48018-6", "Gene studied [ID]", row.get("gene")), ("48004-6", "DNA change (c.HGVS)", row.get("name")),
                ("53037-8", "Genetic variation clinical significance [Imp]", LOINC_CLASS.get(str(row.get("classification")), row.get("classification"))),
                ("48767-8", "Annotation comment [Interpretation] Narrative", "Secondary finding")):
            if value:
                lines.append(_answer(set_id, code, display, value, group, status))
                set_id += 1
    if pdf_bytes:
        encoded = base64.b64encode(pdf_bytes).decode("ascii")
        lines.append(_obx(set_id, "ED", "51969-4", "Genetic analysis report",
                          f"SIRALOOM^AP^PDF^Base64^{encoded}", status=status))
    return SEGMENT_SEPARATOR.join(lines) + SEGMENT_SEPARATOR


def _segment(name: str, values: dict[int, str]) -> str:
    """A segment from field-number -> value, so field positions follow the standard exactly."""
    fields = [""] * (max(values) + 1)
    fields[0] = name
    for number, value in values.items():
        fields[number] = value
    return "|".join(fields)


def mllp_frame(message: str) -> bytes:
    """Minimal Lower Layer Protocol framing: <VT> message <FS><CR>."""
    return b"\x0b" + message.encode("utf-8") + b"\x1c\x0d"
