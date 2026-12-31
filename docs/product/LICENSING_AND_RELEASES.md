# Vendor operations: licensing and releases

This page is for the SIRALOOM vendor, not for customers.

**Without commands:** open `deploy/vendor/license-maker.html` in a browser. It works offline and does both steps below: it makes
the key once, and a license file for each laboratory. The commands do the same.

## One-time: create the license signing key

Run this on a secure vendor machine, never on a customer server:

```bash
uv run siraloom license keygen --private-key-out ~/siraloom-license-signing.key
```

- **Back up the private key offline.** Losing it means you cannot issue renewals;
  leaking it means anyone can forge licenses.
- Store the printed `LICENSE_PUBLIC_KEY=…` value as the GitHub repository variable
  `SIRALOOM_LICENSE_PUBLIC_KEY`. The release workflow seals it inside the program before
  the program is compiled. It is not in the customer's settings file, so the customer cannot replace it.
- **A package that was built without this key is a test package.** It works without a license, and every page and every
  report says "test copy, not for patients". Never sell it.

## Issue a license

1. The customer sends the Installation ID and the machine code; `./siraloomctl installation-id` shows both.
2. Issue a license file:

   ```bash
   uv run siraloom license issue \
     --private-key ~/siraloom-license-signing.key \
     --licensee "Example University Hospital — Genomics Laboratory" \
     --installation-id <customer installation id> --machine <machine code> \
     --edition clinical \
     --modules germline-variant-interpretation \
     --days 365 --max-users 5 --max-analyses 600 \
     --out example-hospital-2027.json
   ```

`--max-users` limits the active staff accounts and `--max-analyses` the analyses until the end of the license (0 = no limit).
   Every start counts, also a second analysis or a reanalysis of the same patient; one that failed or was blocked before its result, or was canceled before
   anything could be read, does not. Canceling after the result, erasing the patient or restoring an older backup gives no analysis back.
   The page `deploy/vendor/license-maker.html` makes the same file without commands and has the plans, with the free trial, ready to choose.

3. Send the JSON file. The customer installs it in one of two ways, both with the same checks: in the browser under
   **Settings, About this installation, Install a license file** (administrator or laboratory director), or on the server with
   `./siraloomctl license install <file>`. Of two valid licenses the one made last is used.

| Edition | Intended for |
|---|---|
| `evaluation` | Time-limited pilots (for example 30–90 days) |
| `research` | Research-use-only laboratories |
| `clinical` | Diagnostic laboratories (after their own validation) |
| `enterprise` | Multi-site / multi-tenant hospital networks |

`--modules '*'` licenses every installed module. List module IDs to sell modules
separately. `siraloom modules` prints the installed module IDs.

**Enforcement:** a package with the key always enforces the license, whatever the settings file says. An invalid,
expired or missing license blocks only *new analyses*, in the web service and again in the worker. An analysis that was
started under a valid license is always finished. Existing records, reports and audit data always
remain accessible. Never change that, because clinical records must stay retrievable.

## End or cancel a license

SIRALOOM runs on the customer's own server. A license with the **online check** can be canceled over the internet; one without it cannot. The ways:

| Case | What to do | When it takes effect |
|---|---|---|
| The customer does not pay for the next year | Do not send a new license file | On the end date in the license. No new analysis starts; records stay readable |
| You are not sure about a customer | Give short licenses (`--days 90`) and send a new file after each payment | At the end of each period |
| You must cancel before the end date, and the license has the online check | Part 5 of the license maker makes the signed list `canceled.json`; put it on the website as `frontend/public/licenses/canceled.json` (merge to main) | Within about a day. A server that cannot read the list for 14 days starts no new analyses either |
| The same, without the online check | Write the license number in `deploy/vendor/canceled-licenses.txt` and build a release | When the customer installs that release. Until then the old version runs to its end date |
| The customer cancels | They run `./siraloomctl license remove` and send the removal code. Check it in part 4 of the license maker, with your copy of the license file | At once; the same license cannot be installed there again |

The contract must say what happens after a cancellation (payment back, deletion of the program, how long records are kept).

## What protects the program

| Protection | How it works | What it does not do |
|---|---|---|
| Private repository | Only the owner and invited people see the source text | |
| License sealed in the program | Signed for one installation, one computer or Kubernetes cluster, and one database (the three parts of the machine code), with an end date. A license without a machine code is refused. After a move new analyses go on for 14 days, then a new license file is needed | A complete copy of a virtual machine together with its database also runs, with the same end date and its own count of analyses |
| Parts of the license check are compared before each analysis | A few lines of Python put beside the program cannot replace the check: the worker stops. Each release tries ten such ways (`scripts/release/license_attacks.py`) | A specialist who rewrites the compiled program itself |
| Online check | Four times a day the server reads the signed public list of canceled licenses from the website and sends nothing. Only for licenses with `online_check`. **The list must always be on the website**, also when it is empty; otherwise these licenses stop after 14 days | A person who changes the program or the certificates of the server can get around it |
| Clock check | Work that lies in the future of the clock, a clock that was set back again and again (15 days in all), a database or a website that knows a later time: new analyses stop. A corrected clock goes on at once; after many changes a new license is needed. If the history itself is wrong: `license issue --accept-clock` | |
| Trial and research marks | "Free trial, not for patients" or "Research use only" stands on every page of a report | 
| Compiled program | `scripts/release/protect_code.py` turns it into machine code; the package has no source text of it. The build stops if any is left | A skilled person with much time can still change it |
| Name of the laboratory | On every page and at the foot of every report page, from the signed license | |
| Updates | An expired license starts no new analysis, also not in a newer version. Send download links only to paying laboratories | |
| Contract | [Draft for your lawyer](LICENSE_AGREEMENT_DRAFT.md) | It is not legal advice |

Database migrations, settings files and the installation scripts are delivered as readable text: the hospital's IT
department must be able to check what they do.

## Build a release

Push a tag `vX.Y.Z` (or run the **SIRALOOM release bundle** workflow manually). The
workflow builds the API, worker and web images and packages
`siraloom-X.Y.Z.tar.gz`. The bundle contains the installer, the Compose definition,
the reverse proxy configuration and the offline image
archive. Attach it to the GitHub release, or deliver it to air-gapped customers on
encrypted media together with the `.sha256` checksum.

To build locally on a Linux/amd64 machine with Docker:

```bash
SIRALOOM_LICENSE_PUBLIC_KEY=… deploy/build-release.sh 1.0.0
```

## Reproducible builds: what a laboratory receives never changes

- Every scientific tool in the worker image (BCFtools/HTSlib/samtools, Ensembl VEP 112–116) is installed
  from a committed **explicit lock**: the exact package URL and MD5 of every file. A release is never built
  from a fresh dependency solve.
- Each release ships as an offline image archive with recorded image digests. A laboratory loads that
  archive; nothing is downloaded or re-resolved on site, so the same release gives the same binaries
  on every installation, forever.
- At runtime SIRALOOM re-checks tool identity before qualification (VEP version and binary SHA-256,
  BCFtools/HTSlib versions) and blocks analyses if anything differs from the qualified contract.
- Upstream channels (conda-forge, bioconda) publish rebuilds regularly. CI detects this weekly and proposes
  a refreshed lock, but the change only reaches laboratories in a new, tested and qualified release that
  they install deliberately. Their validated installation is unaffected.
