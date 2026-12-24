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

## Direct line for HL7 v2 orders (MLLP), without an interface engine

Most LIMS send HL7 v2 over MLLP. SIRALOOM can receive it directly; an interface engine is then only needed to change the
content of messages.

1. Create an integration key in Settings, named for example "LIMS direct line".
2. In the file `.env` beside `siraloomctl` set:

   ```
   LIMS_MLLP_PORT=2575
   LIMS_MLLP_KEY=slk_...
   LIMS_MLLP_ALLOWED_SOURCES=10.20.0.15
   ```

   `LIMS_MLLP_ALLOWED_SOURCES` holds the addresses of the LIMS (also networks such as `10.20.0.0/24`). MLLP has no password:
   every other computer is refused.
3. Encryption (recommended; necessary when the line leaves the laboratory network): put the certificate and its key in the
   folder `tls` of the data directory, readable by the user with number 10001, and set
   `LIMS_MLLP_TLS_CERT=/etc/siraloom/tls/lims.crt` and `LIMS_MLLP_TLS_KEY=/etc/siraloom/tls/lims.key`. With
   `LIMS_MLLP_TLS_CLIENT_CA` the LIMS must also show a certificate.
4. `./siraloomctl restart`, and open this port in the firewall for the LIMS only.
5. Settings, "Connection of this installation", shows whether the line works.

Kubernetes: section `lims` of `values.yaml`. The line is checked by the address it sees: with Docker in rootless mode, or a
load balancer that hides the sender, enter the address of that gateway and limit the access in the firewall.

If SIRALOOM cannot store a message, it closes the connection without an answer. The LIMS must keep an unanswered message
and send it again (the usual setting); a message that arrived after all is recognised and never makes a second case.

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

**Cancelled orders.** ORC-1 `CA`, `OC`, `DC` or `OD`, or a FHIR `ServiceRequest.status` of `revoked` or `entered-in-error`,
cancels the order. The case shows it, no analysis is started and no report is signed. Nothing is deleted and a running
analysis is not stopped. A person can choose "Continue the case" with a reason. Refused (`AE`): an unknown order number,
another patient, a report that is already signed. Later messages for a cancelled order are refused until a person
continues the case.

**One order for each message.** A message with several orders, tests or patients is refused with a reason, so that none is lost.

**Letters.** UTF-8, or the character set named in MSH-18 (for example `8859/1`). A message whose letters cannot be read is
refused (`AR`), never stored with damaged names.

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
