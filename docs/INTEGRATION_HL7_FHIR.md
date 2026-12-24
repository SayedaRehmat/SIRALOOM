# LIMS and hospital integration (HL7 v2 and FHIR)

SIRALOOM receives test orders from a laboratory's LIMS or hospital interface engine and returns signed
results. Every message is stored in the message log (Settings → LIMS and hospital integration) and audited.

## Setting up (laboratory director or organization administrator)

1. **Integration key.** Create a key and enter it in the interface engine as `Authorization: Bearer slk_…`.
   SIRALOOM stores only its SHA-256 fingerprint; a key can be revoked at any time.
2. **Test codes** (`ORDER_TEST_CODES` policy). Map each orderable test code (OBR-4 / `ServiceRequest.code`) to an
   analysis profile, for example `{"codes": [{"code": "WES-TRIO", "system": "L", "resource_profile_id":
   "WES_GRCh38_STANDARD"}]}`. Orders with unmapped codes are refused.
3. **Result delivery** (`RESULT_DELIVERY` policy). HL7 v2 ORU^R01 over HTTPS or MLLP (TLS), or the FHIR R4 Genomics
   bundle over HTTPS. The destination host must also be listed in the installation setting
   `INTEGRATION_RESULT_ALLOWED_HOSTS` (file `.env` beside `siraloomctl`; then `./siraloomctl restart`).

## Orders in

| | HL7 v2 | FHIR R4 |
|---|---|---|
| Endpoint | `POST /api/v1/integration/hl7v2` (body: the ER7 message; MLLP framing tolerated) | `POST /api/v1/integration/fhir/orders` (body: Bundle) |
| Messages | `OML^O21`, `ORM^O01` | Bundle with one `ServiceRequest`, its `Patient` and `Specimen` |
| Reply | `ACK`: `AA` accepted, `AE` not accepted (reason in MSA-3/ERR), `AR` malformed (HTTP 400) | `OperationOutcome` (201 accepted, 422 not accepted) |

Fields used: patient identifier (PID-3), name (PID-5), birth date (PID-7), sex (PID-8); placer order number
(ORC-2/OBR-2, becomes the case identifier); test code (OBR-4); ordering provider (OBR-16); indication (OBR-31);
diagnoses (DG1-3); phenotypes as HPO-coded OBX values; specimen identifier, type and collection time (SPM-2, -4,
-17). The order creates the case and specimen; the laboratory completes the ordered specimen with its VCF sample name (New case, ordered case), confirms the phenotypes and attaches the VCF
(upload or import from laboratory storage).

A message is processed once per message control ID (MSH-10): a resent message returns the original
acknowledgement; the same control ID with different content is refused. An updated order (ORC-1 `XO`/`SC`)
refreshes the order details of the existing case.

## Results out

At report sign-out (and amendment) SIRALOOM queues the result in the same transaction:

* **ORU^R01**: PID, ORC, OBR (result status `F`, or `C` for an amended report), an overall interpretation
  (LOINC 51968-6), one OBX group per reported variant — gene (48018-6), c.HGVS (48004-6), p.HGVS (48005-3), genomic
  variant (81252-9), allelic state (53034-5), clinical significance (53037-8) — and the signed PDF as encapsulated
  data (51969-4) when enabled;
* **FHIR**: the R4 Genomics bundle also available from `GET /api/v1/reports/{id}/fhir`.

Delivery is retried with exponential backoff until the receiver answers `AA`/`CA` (HL7) or 2xx (FHIR); after 8
attempts the message is marked FAILED and can be retried from the message log.
