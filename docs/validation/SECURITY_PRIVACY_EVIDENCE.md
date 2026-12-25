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

Scan of version rc76 (25 December 2026): no critical weakness with an available update. Three critical ones have no update from
Debian yet: Perl (CVE-2026-151128, CVE-2026-151129) and libxml2 (CVE-2026-6653). Whether SIRALOOM's use of these programs is
affected has not been examined. Nine high ones have an update that its publisher has not yet built in (seven in the web server
Caddy, two in the worker). Every new package is built with the newest updates.

## 7. What the laboratory still owns

* Its identity provider's policies (MFA, joiner/leaver process).
* Server hardening, operating-system patching, disk encryption and backup storage.
* Network placement (SIRALOOM is designed for the laboratory's private network).
* Business associate / data-processing agreements for any external service it chooses to enable.
