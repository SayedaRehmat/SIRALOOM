# SIRALOOM security and privacy evidence (for the laboratory's quality file)

What a laboratory's information-security review (ISO 15189:2022 §7.11 laboratory information management,
CAP GEN.41300/GEN.43875-series, HIPAA Security Rule §164.312, GDPR Art. 32) asks for, and where the evidence is.
Every control below is enforced by code and has an automated test; the test names are the evidence.

## 1. Where patient data lives

| Control | Evidence |
|---|---|
| Installed inside the laboratory; patient data, references and results stay on the laboratory's servers. Nothing is sent to SIRALOOM. | `deploy/compose/docker-compose.yml` (all services local; data volumes under `SIRALOOM_DATA_DIR`) |
| External calls are limited to public scientific sources the laboratory enables (ClinGen, PubMed); they carry variant or gene identifiers only, never patient identifiers. | `test_genebe_retry.py`, `test_pubmed_literature_provider.py`; resource registry (each external provider is a registered, approved resource) |
| Notes → HPO suggestions are computed on the server; the note is not stored. | `backend/app/domain/note_phenotypes.py`, `test_note_phenotypes.py` |
| ClinVar submission export contains no patient data. | `test_clinvar_submission.py::test_findings_without_class_or_hgvs_are_listed_as_skipped_and_no_patient_data_leaks` |
| Reports can omit patient identification when the laboratory's policy says so. | `test_report_patient_identification.py` |

## 2. Who can see and change what

| Control | Evidence |
|---|---|
| Every API route requires authentication (except health and the machine-authenticated LIMS endpoints). | `test_api_route_authentication_coverage.py` |
| Tenant isolation: a user can reach only their organization's cases, artifacts, analyses, reports, notifications. Cross-tenant access returns 404. | `test_tenant_object_authorization.py`, `test_route_mutation_tenant_guards.py`, `test_population_route_tenant_guards.py`, `test_resource_execution_plan_tenant_scope.py`, `test_audit_tenant_authorization.py` |
| Role-based permissions (director, bioinformatician, scientist, read-only…) for every mutating action; per-case access lists. | `test_authorization_matrix.py`, `test_p0_mutation_authorization.py`, `test_case_access_control.py`, `test_quality_route_authorization.py` |
| Sign-out only by reporting roles; independent second reviewer when the laboratory requires it. | `test_reporting_signout.py`, `test_review_independence_policy.py` |
| LIMS machine credentials: random keys shown once, stored as SHA-256, revocable; result delivery only to allow-listed hosts over TLS. | `backend/app/integration/service.py`, `test_integration_service.py` |

## 3. Authentication

| Control | Evidence |
|---|---|
| Laboratory identity provider (OIDC: Entra ID, Okta, Keycloak…) or local accounts. | `backend/app/auth/oidc.py`, `test_auth_foundation.py`, `test_auth_environment_boundary.py` |
| Local accounts: scrypt password hashing, password policy, bounded failed-login lockout, sessions invalidated on password change or account disable. | `backend/app/auth/local_auth.py`, `test_auth_onboarding_security.py` |
| Production refuses to start with development identity or default secrets. | `test_auth_environment_boundary.py` |

## 4. Integrity and audit trail

| Control | Evidence |
|---|---|
| Append-only audit trail of every clinical and configuration action, hash-chained (tampering breaks the chain), with actor, time, before/after state and reason. | `backend/app/infrastructure/audit/service.py`, `test_audit_chain_serialization.py`, `test_acmg_assessment_audit_atomicity.py`, `test_organization_access_audit.py` |
| Every uploaded file, staged resource, report PDF and export is stored with its SHA-256 and verified on download. | `test_artifact_download_identity.py`, `test_firebase_artifact_integrity.py`, `test_case_export_download_integrity.py`, `test_csi_index_integrity.py` |
| Signed reports are immutable; corrections create a new version linked to the one it supersedes. | `test_report_version_identity.py`, `test_report_finalization.py` |
| Every result names the exact resource versions, checksums and tool versions it was produced with. | `test_report_resources_section.py`, `test_reanalysis_reproducibility_manifest.py` |
| Error messages returned to users and exports do not leak internal paths or secrets. | `test_case_export_error_redaction.py` |

## 5. Transport and storage

| Control | Evidence |
|---|---|
| HTTPS by default (automatic certificates, or the laboratory's internal CA). | `deploy/compose/Caddyfile` |
| Database and broker reachable only inside the installation's private network; passwords generated at install. | `deploy/compose/docker-compose.yml`, `siraloomctl install` |
| Encrypted backups are the laboratory's storage responsibility; `siraloomctl backup` produces consistent backups (writers paused) with retention. | `test_siraloomctl_backup.py`, `test_laboratory_backup.py` |
| Secrets only in the server environment, never in browser code or reports. | `docs/security.md`; frontend uses no secret `NEXT_PUBLIC_*` variables |

## 6. Dependency vulnerabilities (checked 2026-12-15)

| Component | Finding | Action |
|---|---|---|
| WeasyPrint 68.1 (report PDF) | PYSEC-2026-3940, PYSEC-2026-4311 (fixed in 70.0), PYSEC-2026-3412 | Upgraded to 70.0; report PDF tests pass |
| Next.js 15.5.24 | SSG/ISR cache-poisoning advisories | Upgraded within 15.x to 15.5.29; remaining moderate advisory needs Next 16 (planned) |
| sharp, source-map-js, websocket-driver, PostCSS (frontend build) | high/critical advisories | Fixed within semver ranges where available |
| firebase 11 (only for the optional hosted sign-in) | @grpc/grpc-js advisories via Firestore | Needs firebase 13 (major). Laboratory installations use OIDC or local accounts and do not load Firestore; planned upgrade |
| orjson 3.13.0 | PYSEC-2026-4403…4406 (no fixed release published) | Monitored; orjson parses only server-generated JSON |
| pytest 8.4.2 | PYSEC-2026-1845 | Development only; not in the installed product |

Command used: `pip-audit` on the installed Python environment and `npm audit --omit=dev` on the web application.
To repeat before each release: the same two commands; results go into this table.

**Repeated on 25 December 2026** (93 Python packages, all JavaScript packages): JavaScript 0 findings; Python 1 finding.

| Component | Finding | Action |
|---|---|---|
| Pillow 13.0.0 | CVE-2026-137940 (GHSA-rr9w-vmjp-9cg9): `ImageMath`, division and modulo of whole numbers | No corrected version exists yet; 13.0.0 is the newest. SIRALOOM does not use `ImageMath` and takes no pictures from users: the library is only there to make PDF pages. Accepted; updated when a version is published |

**The complete package** (all six container images with their operating system) is scanned with grype when a package is built.
The result, `SECURITY_SCAN.md`, is stored with the build. A critical weakness for which an update exists stops the release.
Accepted findings and their reason are in `scripts/release/accepted_findings.json`.

Scan of version rc76 (25 December 2026): no critical weakness with an available update, and three critical ones without an update from
Debian. They were examined one by one:

| Number | What it needs | Judgment and action |
|---|---|---|
| CVE-2026-151128, CVE-2026-151129 (Perl, `Module::Load`) | An attacker who chooses the name of a Perl module that a program loads | SIRALOOM never takes such a name from a user or a file. Perl of the operating system is not used and is **removed** from the images. Ensembl VEP brings a Perl of its own, which the general scan does not report; its `Module::Load` is **replaced** by the corrected version 0.40 (same annotations before and after) |
| CVE-2026-6653 (libxml2, XML with an internal DTD) | A program that reads a prepared XML file with libxml2 | SIRALOOM reads XML with another library (expat, in Python). libxml2 was only there for a file-type list that is not needed; it is **removed** |

The web server (Caddy) is built from its source with the newest Go and libraries, because it is the program the network reaches directly and
its ready-made image had seven high findings with an update. `curl` is removed from it.

**Perl modules of Ensembl VEP** are compared with the list of the CPAN Security Group in each release (`scripts/release/perl_weaknesses.py`).
Findings on 25 December 2026: 22 entries. Six concern Perl 5.32 itself (prepared regular expressions, Windows, 32-bit builds, threads); the others are in
modules that VEP did not load in the run examined. VEP runs with `--offline`, fixed options and a file that SIRALOOM has written itself, so a user cannot supply a
regular expression or a module name. They are accepted and listed again in each release.

**After delivery.** The inventory of each package is stored. A weekly job (`security-watch.yml`) compares it with the lists of that day and
reports a new critical weakness that has an update. SIRALOOM never updates itself at the laboratory: a correction comes as a new package,
tested by an upgrade of an installation with a patient in it and by restoring a backup, and the laboratory decides when to install it.

## 7. What the laboratory still owns

* Its identity provider's policies (MFA, joiner/leaver process).
* Server hardening, operating-system patching, disk encryption and backup storage.
* Network placement (SIRALOOM is designed for the laboratory's private network).
* Business associate / data-processing agreements for any external service it chooses to enable.
