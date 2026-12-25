# SIRALOOM — Installation Guide (single server)

This guide installs the SIRALOOM platform, with its first product module
**Germline Variant Interpretation**, on one Linux server inside your
organization. All patient data, reference genomes and scientific resources stay
on this server. SIRALOOM does not send data to the vendor or to any third party.

## 1. Server requirements

| | Minimum (evaluation, panels) | Recommended (exomes) |
|---|---|---|
| CPU | 4 x86-64 cores | 16 cores |
| Memory | 16 GiB | 64 GiB |
| Disk | 200 GB SSD | 1–2 TB SSD (references, resource packs, VCF archive) |
| OS | Any 64-bit Linux with Docker Engine 24+ and Docker Compose v2, **or** Apptainer 1.2+ (Singularity) without Docker and without root | Ubuntu 24.04 LTS / RHEL 9 |
| Network | Inbound HTTPS (443) from users' workstations | Internal DNS name and your hospital TLS certificate |

Internet access is **not** required when installing from the offline bundle.

SIRALOOM reads the number of processors and the memory of the server itself. An analysis that runs alone uses
all processors; analyses that run together share them. A small server works the same way, only slower. A virtual
machine or container limit is respected. No setting is needed.

Which form to choose:

| Your site | Use |
|---|---|
| One server, Docker allowed | Docker (sections 2 to 6) |
| Docker not allowed, university or national computing center, Slurm cluster | Apptainer / Singularity (section 10) |
| Hospital Kubernetes platform | Helm chart (section 9) |

## 2. Install

```bash
tar -xzf siraloom-<version>.tar.gz
cd siraloom-<version>
sudo ./siraloomctl load images/siraloom-images-<version>.tar.gz   # offline sites
sudo ./siraloomctl install
```

The installer asks for:

- **Data directory**, for example `/srv/siraloom`. Put it on encrypted, backed-up storage.
- **Server address**: the DNS name users will open, for example `siraloom.hospital.org`.
  SIRALOOM answers only at this name. Several names are possible: `siraloom.hospital.org, siraloom.local`.
  To open it by IP address, or without a DNS name, answer `:443`: SIRALOOM then answers at every address of the server
  (the browser warns, because no certificate can be prepared for an unknown address).
- **TLS mode**:
  - `internal`: the installation's own certificate authority, for intranets;
  - an email address: an automatic public certificate, if the server is reachable from the internet;
  - `/path/cert.pem /path/key.pem`: your hospital's certificate. Put both files in `<data>/tls` and answer
    `/etc/siraloom/tls/cert.pem /etc/siraloom/tls/key.pem`.
- **Identity**:
  - `local`: built-in SIRALOOM accounts;
  - `oidc`: your single sign-on provider, such as Keycloak, Microsoft Entra ID, ADFS or Okta.

For an installation without questions, give the answers after `sudo` (not every system passes them on with `sudo -E`):

```bash
sudo env SIRALOOM_NONINTERACTIVE=1 INSTALL_SITE_ADDRESS=siraloom.hospital.org INSTALL_DATA_DIR=/srv/siraloom INSTALL_TLS=internal INSTALL_AUTH_PROVIDER=local ./siraloomctl install
```

The installer generates all secrets into `.env` (mode 600). It starts the
services, applies database migrations and prints your **Installation ID**.

## 3. First laboratory and administrator

- **Built-in accounts:** open `https://<server>/setup` and create the laboratory and its first administrator.
  This page closes permanently after first use.
  The command-line alternative is `./siraloomctl create-admin --organization "…" --email …`.
- **OIDC:**
  - register a *public* client with PKCE in your identity provider;
  - set the redirect URI to `https://<server>/auth/callback`;
  - sign in once, and create the laboratory on the first-login screen.

Invite colleagues from the application. Roles are:

- organization administrator;
- lab director;
- clinical geneticist;
- reviewer;
- bioinformatician;
- lab scientist;
- read-only.

## 4. License

Send the Installation ID (`./siraloomctl installation-id`) to SIRALOOM, then install
the license file you receive:

```bash
sudo ./siraloomctl license install license.json
```

Without a valid license, the application stays fully accessible. Only *starting
new analyses* is disabled. Your records, reports and audit trail are never locked.

## 5. Scientific resources

Interpretation requires approved resources. The analysis resource preflight
names any that are missing. Place reference packages under
`<data>/references`. Then register, qualify and approve each resource in
**Resources** (approval needs a lab director or organization administrator):

1. reference genome package (GRCh38 or GRCh37 FASTA + index);
2. annotation engine (Ensembl VEP with an offline cache);
3. population frequencies (gnomAD release);
4. ACMG/AMP rule specification (ClinGen SVI-aligned).

## 6. Connect the LIMS or hospital system (optional)

SIRALOOM receives orders and returns signed results as HL7 v2 or FHIR R4. The steps for your LIMS supplier are in
`LIMS_AND_HOSPITAL_INTEGRATION.md` beside this guide. In short: create an integration key in Settings, map your test codes,
enter the address of the LIMS in Settings and in `INTEGRATION_RESULT_ALLOWED_HOSTS` (file `.env`), restart, and send one
test order. Every LIMS uses its own codes and message variants: plan a connection test together with the supplier.

## 7. Operations

| Task | Command |
|---|---|
| Health check | `./siraloomctl doctor` |
| Status / logs | `./siraloomctl status`, `./siraloomctl logs api` |
| Backup (database dump, case artifacts, license and configuration; checksummed; incremental: unchanged files are hard links to the previous backup, so a daily backup costs only what was added that day; keeps the newest 5) | `./siraloomctl backup` (to `SIRALOOM_BACKUP_DIR`, or a directory given on the command line; add `--include-resources` to also copy staged scientific resources) |
| Restore into a new, empty installation | `./siraloomctl restore /mnt/backup/siraloom-backup-…` |
| Upgrade (always dumps the database first, which is what an upgrade changes, then takes an incremental backup; migrations are automatic) | `./siraloomctl upgrade <version>` (`--backup-dir DIR`, or `--skip-backup REASON` when the data is protected another way) |
| Reset a built-in account password | `docker compose exec api siraloom reset-password --email …` |

Set `SIRALOOM_BACKUP_DIR` in `.env` to storage that is not the data disk (a second volume, NFS or a mounted
object-storage bucket): a backup on the same disk does not survive a disk failure, and `siraloomctl` warns about
it. Schedule a daily `siraloomctl backup`. Test a
restore at least once per quarter on a separate machine.

## 8. Clinical-use boundary

SIRALOOM provides decision support for qualified laboratory professionals. It is
not a regulatory-cleared diagnostic device. Classification, reportability and
sign-out are human decisions recorded in the audit trail. Before using any module
for patient care, your laboratory must validate it for its assay, under its
accreditation framework (for example CAP/CLIA, ISO 15189 or IVDR in-house
exemption). The validation documentation in `docs/validation` supports that work.

## 9. Kubernetes installation (larger laboratories and hospital clusters)

```bash
helm install siraloom ./helm/siraloom -n siraloom --create-namespace \
  --set ingress.host=siraloom.hospital.org --set ingress.tlsSecretName=siraloom-tls \
  --set storage.data.storageClass=<ReadWriteMany class> --set storage.references.storageClass=<ReadWriteMany class>
```

| Setting | Meaning |
|---|---|
| `identity.provider=oidc` with `identity.oidc.issuer` and `identity.oidc.clientId` | Sign in through the hospital's identity provider. |
| `database.bundled=false` with `database.externalUrl` | Use the hospital's managed PostgreSQL. |
| `existingSecret` | Use secrets from your own secret store instead of chart-generated ones. |
| `image.workerVariant=-vep112` (or `-vep113`, `-vep114`, `-vep115`) | Laboratories on an older Ensembl release. |
| `worker.replicas` | Scale analysis capacity. |
| `licensing.existingLicenseSecret` | Mount the activated license. |
| `storage.labStorage.existingClaim` | The sequencer's or secondary-analysis share, read-only: files are imported in place instead of uploaded. |
| `database.storageSize` | One whole genome needs about 45 GB until it is archived. Use 500 GB or more for genomes. |
| `worker.resources.limits.memory` | 40 GB is enough for one whole genome per worker pod. Panels and exomes need less than 16 GB. |
| `policy.archiveAfterDays` | Archive finished analyses after this many days, so that the database does not fill. |

An upgrade is `helm upgrade` with the chart of the new package. The installation number and all data are kept, the
database is migrated once, and a changed setting restarts the services that use it.

Without internet access, load `images/siraloom-images-<version>.tar.gz` into your own registry and set `image.registry`.

Shared data and reference volumes must support ReadWriteMany: NFS, CephFS, Azure Files or EFS. The root folder of the data
volume must be writable for the user with number 10001 (on NFS: `chown 10001:10001` on the server); if it is not, the pods
say so in the log of the container `folders`.

## 10. Apptainer / Singularity installation (no Docker, no root)

Use a normal account (a service account), not root. The commands are the same as with Docker:

```bash
tar -xzf siraloom-<version>.tar.gz
cd siraloom-<version>
export SIRALOOM_ENGINE=apptainer     # only needed when Docker is installed too
./siraloomctl load images/siraloom-images-<version>.tar.gz
./siraloomctl install
```

- `load` converts the images to `.sif` files once. It needs `python3`.
- Users open `https://<server>:8443`: without root, ports below 1024 are not available. Set `INSTALL_HTTPS_PORT`
  before `install` to choose another port.
- Database, queue and API listen on the server itself only (127.0.0.1). Port 8000 must be free.
- `backup`, `restore`, `upgrade`, `doctor`, `status` and `logs` work as described in section 7.

`./siraloomctl supervise` starts everything and restarts any service that stops. Run it as a service so it also
starts after a reboot (`loginctl enable-linger <account>` once, by the administrator):

```ini
# ~/.config/systemd/user/siraloom.service
[Service]
ExecStart=/srv/siraloom-<version>/siraloomctl supervise
TimeoutStopSec=300
Restart=on-failure
[Install]
WantedBy=default.target
```

**More computing power from a Slurm cluster (preview, not yet validated on a real cluster).** Put the data directory on
storage that all nodes share, set `SIRALOOM_CLUSTER_ADDRESS=<private address of the main server>` in `.env`, restart, and
submit extra workers with `sbatch --cpus-per-task=32 --mem=64G --wrap "./siraloomctl worker"`. The database and queue are
then reachable from the cluster network with a password but without encryption: use a private network only.
