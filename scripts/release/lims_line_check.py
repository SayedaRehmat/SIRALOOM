#!/usr/bin/env python3
"""Release test of the direct LIMS line of an installed package (standard library only).

    lims_line_check.py key    <base-url>                    prints a new integration key
    lims_line_check.py send   <host> <port> [--ca F] [--cert F --key F] [--refused]
    lims_line_check.py verify <base-url>                    the orders sent before are cases with the right state

``send`` plays the LIMS: a new order, a change, an order for the unknown test code and a cancellation, all in the
published STARLIMS layout. It runs separately so that it can be started from another computer (or network namespace).
"""
import json
import os
import socket
import ssl
import sys
import urllib.error
import urllib.request

EMAIL, PASSWORD = "smoke-admin@siraloom.invalid", "Smoke-Test-Passw0rd!"
DIRECTOR = "smoke-director@siraloom.invalid"
CODE = "1320"


def call(base, method, path, body=None, token=None):
    context = ssl._create_unverified_context()   # the test installation makes its own certificate
    request = urllib.request.Request(f"{base}/api/v1{path}", method=method,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json",
                                              **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(request, timeout=60, context=context) as answer:
            return json.loads(answer.read() or b"null")
    except urllib.error.HTTPError as exc:
        sys.exit(f"FAIL  {method} {path}: HTTP {exc.code} {exc.read().decode()[:300]}")


def login(base, email=EMAIL):
    return call(base, "POST", "/auth/local/login", {"email": email, "password": PASSWORD})["access_token"]


def expect(name, condition, info=""):
    if not condition:
        sys.exit(f"FAIL  {name}: {info}")
    print(f"PASS  {name}")


def order(run, control, step, code=CODE, number=None):
    number = number or f"PO{run}"
    return "\r".join([
        f"MSH|^~\\&|SENDINGAPP|SENDINGFAC|LAN^23D0650909^CLIA|LAB|20240521140002||OML^O21^OML_O21|{run}-{step}|T|2.5.1|||AL|AL",
        "PID|1||PATID0001^^^ASSIGNINGAUTHORITY^MR||منى^Bobby^^^^^L|Brady^Carol^A^^^^M|20220501|M",
        f"ORC|{control}|{number}|FO104227|GO104227|||||202405211400|||0001011111^LAST^FIRST^^^^^^NPI",
        f"OBR|1|{number}|FO104227|{code}^Exome^L|||202405211400|||||||||0001011111^LAST^FIRST",
        "DG1|1||Z11.3^Screen^I10|||F", "SPM|1|SID104227||119364003^Serum specimen (specimen)^SCT|||||||||||||202405211400|"]) + "\r"


def send(host, port, options):
    def talk(messages):
        raw = socket.create_connection((host, int(port)), timeout=20)
        if "ca" in options:
            context = ssl.create_default_context(cafile=options["ca"])
            if "cert" in options:
                context.load_cert_chain(options["cert"], options["key"])
            raw = context.wrap_socket(raw, server_hostname=host)
        answers = []
        with raw:
            for message in messages:
                raw.sendall(b"\x0b" + message.encode() + b"\x1c\r")
                data = b""
                while not data.endswith(b"\x1c\r"):
                    part = raw.recv(65536)
                    if not part:
                        raise ConnectionError("closed without an answer")
                    data += part
                answers.append(next(s for s in data.decode().split("\r") if s.startswith("MSA")))
        return answers
    run = os.environ.get("LIMS_RUN", "1")
    if "refused" in options:
        try:
            answer = talk([order(run + "X", "NW", "refused")])
        except OSError:
            print("PASS  this sender is refused")
            return
        sys.exit(f"FAIL  this sender should be refused: {answer}")
    new, changed, unknown, cancel = talk([
        order(run, "NW", 1), order(run, "XO", 2), order(run, "NW", 3, code="NOPE", number=f"NO{run}"), order(run + "C", "NW", 4)])
    expect("new order accepted over the direct line", new.startswith("MSA|AA|"), new)
    expect("changed order accepted", changed.startswith("MSA|AA|"), changed)
    expect("unknown test code refused with the reason", unknown.startswith("MSA|AE|") and "not mapped" in unknown, unknown)
    cancelled = talk([order(run + "C", "CA", 5)])[0]
    expect("cancellation accepted", cancel.startswith("MSA|AA|") and cancelled.startswith("MSA|AA|"), cancelled)


def main():
    action, args = sys.argv[1], sys.argv[2:]
    if action == "key":
        base = args[0]
        platform = call(base, "GET", "/platform")
        terms = platform.get("terms_version")
        if platform["setup_required"]:
            call(base, "POST", "/auth/local/bootstrap", {"organization_name": "Smoke Test Laboratory", "email": EMAIL,
                                                         "password": PASSWORD, "display_name": "Smoke Admin", "accepted_terms": terms})
        token = login(base)
        # Test codes are approved by a laboratory director, so one is invited as a laboratory would do it.
        invited = call(base, "POST", "/auth/invitations", {"email": DIRECTOR, "role": "lab_director"}, token)
        director = call(base, "POST", "/auth/local/invitations/accept", {
            "token": invited["invitation_token"], "email": DIRECTOR, "password": PASSWORD, "display_name": "Smoke Director", "accepted_terms": terms})
        call(base, "PUT", "/laboratory-policies/ORDER_TEST_CODES", {
            "value": {"codes": [{"code": CODE, "system": "L", "resource_profile_id": "WES_GRCh38_STANDARD"}]},
            "sop_reference": "SOP-IT-001", "reason": "Release test of the direct line"}, director["access_token"])
        print(call(base, "POST", "/integration/credentials", {"name": "LIMS direct line"}, token)["key"])
    elif action == "send":
        options, rest = {}, args[2:]
        while rest:
            name = rest.pop(0).removeprefix("--")
            options[name] = True if name == "refused" else rest.pop(0)
        send(args[0], args[1], options)
    elif action == "verify":
        run, token = os.environ.get("LIMS_RUN", "1"), login(args[0])
        cases = {c["case_identifier"]: c for c in call(args[0], "GET", "/cases", token=token)}
        case = cases.get(f"PO{run}") or {}
        expect("the order is a case with the patient's name in its own letters",
               ((case.get("clinical_context") or {}).get("patient") or {}).get("full_name") == "Bobby منى", list(cases))
        expect("the cancelled order is shown as cancelled", (cases.get(f"PO{run}C") or {}).get("order_cancelled"), list(cases))
        expect("no case for the unknown test code or a refused sender", f"NO{run}" not in cases and f"PO{run}X" not in cases)
        line = call(args[0], "GET", "/integration/connection", token=token)["mllp"]
        expect("Settings shows that the line works", line.get("answers") and line.get("key_valid"), line)
    else:
        sys.exit(__doc__)


main()
