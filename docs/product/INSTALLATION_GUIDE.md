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
| Disk | 200 GB SSD | 1–2 TB SSD (reference data, database, VCF archive; one whole genome needs about 45 GB until it is archived) |
| OS | Any 64-bit Linux with Docker Engine 24+ and Docker Compose v2, **or** Apptainer 1.2+ (Singularity) without Docker and without root | Ubuntu 24.04 LTS / RHEL 9 |
| Network | Inbound HTTPS (443) from users' workstations | Internal DNS name and your hospital TLS certificate |

Internet access is **not** required when installing from the offline bundle. The reference data (section 5) can be downloaded
on another computer and copied.

SIRALOOM reads the number of processors and the memory of the server itself. An analysis that runs alone uses
all processors; analyses that run together share them. A small server works the same way, only slower. A virtual
machine or container limit is respected. No setting is needed.

**Processor:** Intel or AMD, 64 bit (`uname -m` prints `x86_64`). ARM servers (Apple, Ampere, AWS Graviton) are not supported; the
installer says so. **Linux:** each release is installed and tested on Ubuntu 24.04. The programs run inside the delivered images, so
another Linux works the same way when Docker or Apptainer runs on it, but test it before patient work. On Red Hat, Rocky or
AlmaLinux with SELinux the installer marks the data folder for containers; mark a folder of your own that you connect
(`SIRALOOM_LAB_STORAGE_DIR`, `SIRALOOM_EXISTING_REFERENCES_DIR`) yourself. Updates of the operating system do not change the
scientific programs or results: they are part of the images and change only with a new SIRALOOM version.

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

SIRALOOM needs the ports 443 and 80. When another program of the server uses them, the installer says which one; stop it, or give
SIRALOOM other ports with `INSTALL_HTTPS_PORT=8443 INSTALL_HTTP_PORT=8080`.

For an installation without questions, give the answers after `sudo` (not every system passes them on with `sudo -E`):

```bash
sudo env SIRALOOM_NONINTERACTIVE=1 INSTALL_ACCEPT_LICENSE=yes INSTALL_ACCEPTED_BY="your name, your laboratory" INSTALL_SITE_ADDRESS=siraloom.hospital.org INSTALL_DATA_DIR=/srv/siraloom INSTALL_TLS=internal INSTALL_AUTH_PROVIDER=local ./siraloomctl install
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

Invite colleagues under **Workspace Settings**. You need at least a laboratory director and a clinical geneticist. Who may do
what, and everything that is done in the browser, is described in the user manual (`user-manual/en.html`, `user-manual/ar.html`;
also in the menu of SIRALOOM).

## 4. License

Send the Installation ID and the machine code (`./siraloomctl installation-id` shows both) to SIRALOOM, then install
the license file you receive:

```bash
sudo ./siraloomctl license install license.json
```

Without a valid license, the application stays fully accessible. Only *starting
new analyses* is disabled. Your records, reports and audit trail are never locked. An analysis that was started before the
license ended is finished. The name in the license stands in the menu and at the foot of each report page.

**To stop using SIRALOOM:** tell SIRALOOM that you do not renew, download the signed reports you must keep, then remove the license:

```bash
sudo ./siraloomctl license remove
```

The command shows a removal code: send it to SIRALOOM, it proves that the license is no longer in use. The same license file cannot be
installed again. No new analysis starts after that. Cases, reports and the audit trail stay readable for as long as you keep the server. Nothing is
deleted by this command; deleting patient data is a separate decision of your laboratory. On Kubernetes, run
`kubectl exec deploy/<release>-siraloom-api -- siraloom license remove`, then delete the license secret.

The license belongs to one server. When you move SIRALOOM to another computer, new analyses go on for 14 days; ask for a new
license file in this time and send the new machine code. Cases and reports always stay open. The machine code is a short
fingerprint of the numbers of the operating system and the computer; it holds no patient data.

Some licenses need an **online check** (your offer says so). The server then reads the public file
`https://siraloom.vercel.app/licenses/canceled.json` a few times a day; allow this address in the firewall (HTTPS, port 443). Nothing
about your laboratory or a patient is sent. `./siraloomctl license status` shows whether the file can be read. After 14 days without
contact new analyses wait until it can be read again; cases and reports stay open. Behind a proxy, write `HTTPS_PROXY=...` and
`NO_PROXY=postgres,redis,api,localhost` into the file `.env`, then run `./siraloomctl restart`.

## 5. Reference data

SIRALOOM contains no reference data: each laboratory takes them from the publishers and approves them. Plan one evening for it.

**Step 1: download.** One command fetches the public sources, checks them and prepares them for SIRALOOM:

```bash
sudo ./siraloomctl fetch-references
```

| Item | Content | Download | Space afterwards |
|---|---|---|---|
| `reference` | Human genome GRCh38 (NCBI) | 1 GB | 1 GB |
| `vep` | Ensembl VEP 116 cache | 28 GB | 28 GB, and as much again when it is installed |
| `gnomad` | gnomAD v4.1 exomes, all chromosomes, reduced to the values SIRALOOM reads | about 180 GB | about 6 GB |
| `clinvar` | ClinVar, newest monthly release | 6 GB | 6 GB |
| `hpo` | Human Phenotype Ontology, diseases, genes | 0.1 GB | 0.1 GB |
| `clingen` | ClinGen gene-disease validity, dosage list | small | small |
| `alphamissense` (only when named) | AlphaMissense scores (CC BY 4.0) | 0.7 GB | 0.7 GB |
| `exomiser` (only when named) | Exomiser 15.1.0 and data 2512 (AGPL-3.0) for ranking by symptoms; Java 21 is part of the worker | 37 GB | about 90 GB |

The command can be stopped and started again: it goes on where it was. Only some items: `./siraloomctl fetch-references clinvar hpo`.

*Smaller download with a pack:* most of the download is gnomAD, and only a tenth of it is needed. A prepared pack holds that part (about 6 GB),
so the whole download is about 40 GB in place of 215 GB. You receive the pack on a disk or as an https address, together with its checksum:

```bash
sudo ./siraloomctl fetch-references --pack /mnt/usb/gnomad-v4.1-exomes --pack-checksum <64 characters>
```

Every file is compared with the checksum; a changed file is refused. A laboratory that has already downloaded gnomAD can make a pack for its
other sites: `./siraloomctl fetch-references --make-pack`.

*Data your laboratory already has:* you do not have to download it again. Write the folder into `.env`, for example
`SIRALOOM_EXISTING_REFERENCES_DIR=/mnt/bioinformatics/references`, and run `./siraloomctl restart`. The page Reference data then also
finds the files there (reference genome, VEP cache, gnomAD, ClinVar, Exomiser, scores). SIRALOOM only reads this folder. It makes its own
copy when a source is installed, so that a file changed later by somebody else can never change a result. Only the very large files are
read where they are (prediction scores, gnomAD by chromosome, Exomiser): SIRALOOM remembers their size and date, and if one is changed or moved, new
analyses wait until the release is installed again. On Kubernetes, name your volume
in `storage.references.existingClaim`.

*Server without internet:* unpack SIRALOOM on another Linux computer with Docker or Apptainer, `load` the images, run
`./siraloomctl fetch-references --to /mnt/transfer/references`, and copy the folder to `<data>/references` of the server.
Behind a proxy: set `HTTPS_PROXY` first.

**Step 2: install and approve.** Open **Reference data** in SIRALOOM and press *Install all files found*, or install each source by itself.
Wait until the files are checked (VEP takes the longest: it is unpacked). The laboratory director reads the results of the checks and
presses *Approve all and use*; a source whose check left a question is decided by itself. SIRALOOM
sees the folder `<data>/references` as `/data/references`.

**Step 3: rules.** Open **ACMG specifications**, install the general rule set or the ClinGen expert-panel rules, compare the
cut-offs with your SOP and approve them.

Licensed sources (REVEL for commercial use, SpliceAI, CADD, OMIM, HGMD) are described in `LICENSED_DATA.md`: copy the files you
have a license for into the same folder and install them on the same page.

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
| Backup (database dump, case artifacts, license and configuration; checksummed; incremental: unchanged files are hard links to the previous backup, so a daily backup costs only what was added that day; keeps the newest 5; the laboratory can go on working meanwhile) | `./siraloomctl backup` (to `SIRALOOM_BACKUP_DIR`, or a directory given on the command line; add `--include-resources` to also copy staged scientific resources) |
| Restore into a new, empty installation | `./siraloomctl restore /mnt/backup/siraloom-backup-…` |
| Upgrade | see below |
| Newer reference data | On the page Reference data press *Look for new releases*, then *Install a new release* (ClinVar, HPO, disease annotations, ClinGen validity). Without internet: `./siraloomctl fetch-references clinvar` on another computer, copy the file, then *Install a new release* |
| Reset a built-in account password | `./siraloomctl reset-password --email …` (`--remove-second-factor` when the phone is lost) |

Set `SIRALOOM_BACKUP_DIR` in `.env` to storage that is not the data disk (a second volume, NFS or a mounted
object-storage bucket): a backup on the same disk does not survive a disk failure, and `siraloomctl` warns about
it. Schedule a daily `siraloomctl backup`. Test a
restore at least once per quarter on a separate machine.

### Upgrade to a new version

Unpack the new package beside the old one and let it take over the installation. **Do not run `install` again**: it is for an
empty data directory, and it refuses one that already holds a database.

```bash
tar -xzf siraloom-<new version>.tar.gz
cd siraloom-<new version>
sudo ./siraloomctl upgrade-from /path/to/siraloom-<old version>
```

It loads the images, dumps the database, makes an incremental backup, stops the old version, converts the database and starts
the new version. Analyses that were running go on afterwards. All data, accounts and settings stay. `--backup-dir DIR` chooses
another place for the backup; `--skip-backup REASON` is for data that is protected in another way.

If it fails, the old folder is unchanged and its `./siraloomctl start` starts the old version. If the database was already
converted, restore the dump made before the upgrade. Afterwards run your known samples once and compare. With Apptainer, also
change the path in the systemd service (section 10).

## 8. Clinical-use boundary

SIRALOOM provides decision support for qualified laboratory professionals. It is
not a regulatory-cleared diagnostic device. Classification, reportability and
sign-out are human decisions recorded in the audit trail. Before using any module
for patient care, your laboratory must validate it for its assay, under its
accreditation framework (for example CAP/CLIA, ISO 15189 or IVDR in-house
exemption). The documents in the folder `validation` support that work.
Programs of others that are part of SIRALOOM, with their licenses: `THIRD_PARTY_NOTICES.md`.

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

The license belongs to one cluster. Its machine code (`SIRALOOM_MACHINE` in the ConfigMap of the release) is a short fingerprint of
the number that Kubernetes gave the cluster; nodes can be added or replaced without a new license. Tools that only render the chart,
such as Argo CD, cannot read it: set `licensing.machineCode` there to the first twelve capital letters and digits of
`printf 'siraloom %s' "$(kubectl get namespace kube-system -o jsonpath='{.metadata.uid}')" | sha256sum`, followed by `-0`.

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

## Public knowledge files the laboratory installs (optional)

SIRALOOM ships none of these files and fetches none of them. Each one is downloaded by the laboratory under its own
license and installed with a setting. Without a file, the lane that would read it works exactly as before and says that
the source is not installed. **None of these sources is turned into a class.** They are shown to the reviewer beside
ClinVar and gnomAD, and the published rules (Riggs 2020 for copy numbers, McCormick 2020 for mitochondrial DNA) decide
what counts as evidence.

| Setting | File | License | What it adds |
|---|---|---|---|
| `MITOMAP_DISEASE_FILE` | MITOMAP's table of confirmed and reported mitochondrial disease variants, as CSV or TSV | free for academic use; **a commercial license is the laboratory's decision**, from mitomap.org | The disease a mitochondrial variant has been reported with, and MITOMAP's own status for that report ("Cfrm", "Reported"), printed in the report |
| `DGV_VARIANTS_FILE` | The Database of Genomic Variants table, `GRCh38_hg38_variants_*.txt` | free with attribution (Lappalainen 2013, PMID 23193291; MacDonald 2014, PMID 24174537) | How many people in public studies carry a copy-number change like this one |
| `DECIPHER_POPULATION_FILE` | DECIPHER's population copy-number file | **a license agreement is needed for commercial use** (Firth 2009, PMID 19344873) | The same, from DECIPHER's population set |

A copy-number record counts as "the same change" when it and the call share at least half of each other. That share is
`cnv.catalog_overlap` in `docs/validation/LIMITS_AND_THEIR_STANDARDS.md`: no standard publishes one, so the laboratory
owns it.

## Cytogenetic band file (optional)

`CYTOGENETIC_BANDS_FILE` points at the `cytoBand.txt` or `cytoBand.txt.gz` of GRCh38. With it SIRALOOM writes the **ISCN 2020**
name of a copy number and of a rearrangement beside the HGVS name, for example `arr[GRCh38] 7q11.23(72,726,578_74,139,390)x1`
and `t(9;22)(q34.1;q11.23)`. ACMG's 2021 technical standard for chromosomal microarray analysis (Shao 2021, PMID 34131312)
requires a report to use ISCN. Without the file SIRALOOM writes no band and no `arr` name: a band cannot be guessed. A result
about the **number of chromosomes** carries its ISCN karyotype (`47,XY,+21`, `mos 47,XX,+21[25]/46,XX[75]`) with no extra file.
