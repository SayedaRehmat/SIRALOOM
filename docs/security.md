# Security notes

Tenant identity is resolved on the FastAPI server from a verified Firebase token and an active server-side membership. Case and artifact routes enforce organization ownership and return 404 for cross-tenant case access.

Firestore and Storage rules default deny all unmatched paths. Artifact/report paths are organization scoped. Rules are defense in depth; the FastAPI service must also authorize every database object and storage operation.

`GENEBE_API_KEY`, Firebase Admin credentials, database passwords, and other server secrets belong only in the deployment secret manager or private runtime environment. They must never be in `NEXT_PUBLIC_*`, source control, browser requests, logs, or generated reports.

## Sign-in, signature and patient data

- **Second sign-in step** (built-in accounts): six digits from any authenticator app (RFC 6238), page "My account". The secret is stored encrypted, a code counts once, ten recovery codes replace a lost phone. The laboratory director can require it for everybody (Workspace Settings, "Signing in and signing reports"). When phone and codes are lost: `./siraloomctl reset-password --email NAME@LAB --remove-second-factor`. Laboratories with their own identity provider (OIDC) switch the second step on there.
- **Password at signing**: signing a report asks for the password again (default on; built-in accounts). The audit trail records that it was checked. With OIDC the identity provider decides how fresh a sign-in must be; SIRALOOM cannot ask for that password.
- **Erasing a patient** (page "Erase patient data", laboratory director and organization administrator): removes every row and file of one case, also refused orders with the same number and mentions in other cases. What stays: date, person, legal basis and counts, and the audit entries without their content; their hashes stay, so the trail can still be verified. Not reachable from SIRALOOM: backups, original sequencing files, the LIMS, sent reports. Restoring an older backup brings the case back: erase it again afterwards. Check the retention time for reports in your country first.
- **Email** never contains patient data: it gives the kind and number of messages and a link.
