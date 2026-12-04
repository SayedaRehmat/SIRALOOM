# Vendor operations: licensing and releases

This page is for the SIRALOOM vendor, not for customers.

## One-time: create the license signing key

Run this on a secure vendor machine, never on a customer server:

```bash
uv run siraloom license keygen --private-key-out ~/siraloom-license-signing.key
```

- **Back up the private key offline.** Losing it means you cannot issue renewals;
  leaking it means anyone can forge licenses.
- Store the printed `LICENSE_PUBLIC_KEY=…` value as the GitHub repository variable
  `SIRALOOM_LICENSE_PUBLIC_KEY`. The release workflow places it in every bundle, and
  the installer writes it into the customer's `.env`.

## Issue a license

1. The customer sends their Installation ID (`./siraloomctl installation-id`).
2. Issue a license file:

   ```bash
   uv run siraloom license issue \
     --private-key ~/siraloom-license-signing.key \
     --licensee "Example University Hospital — Genomics Laboratory" \
     --installation-id <customer installation id> \
     --edition clinical \
     --modules germline-variant-interpretation \
     --days 365 --max-users 25 \
     --out example-hospital-2027.json
   ```

3. Send the JSON file. The customer runs `./siraloomctl license install <file>`.

| Edition | Intended for |
|---|---|
| `evaluation` | Time-limited pilots (for example 30–90 days) |
| `research` | Research-use-only laboratories |
| `clinical` | Diagnostic laboratories (after their own validation) |
| `enterprise` | Multi-site / multi-tenant hospital networks |

`--modules '*'` licenses every installed module. List module IDs to sell modules
separately. `siraloom modules` prints the installed module IDs.

**Enforcement:** with `LICENSE_ENFORCEMENT=enforce`, an invalid, expired or missing
license blocks only *new analyses*. Existing records, reports and audit data always
remain accessible. Never change that, because clinical records must stay retrievable.

## Build a release

Push a tag `vX.Y.Z` (or run the **SIRALOOM release bundle** workflow manually). The
workflow builds the API, worker and web images and packages
`siraloom-X.Y.Z.tar.gz`. The bundle contains the installer, the Compose definition,
the reverse proxy configuration, the license public key and the offline image
archive. Attach it to the GitHub release, or deliver it to air-gapped customers on
encrypted media together with the `.sha256` checksum.

To build locally on a Linux/amd64 machine with Docker:

```bash
SIRALOOM_LICENSE_PUBLIC_KEY=… deploy/build-release.sh 1.0.0
```
