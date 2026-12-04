# SIRALOOM

**SIRALOOM is a unified, modular and infrastructure-independent genomic
platform.** Laboratories deploy and operate it within their own infrastructure,
using their own compute, storage, data and resources. Hosted deployments are also
supported.

It brings scientific intelligence, genomic data and resource management,
bioinformatics execution, workflow orchestration, laboratory operations and
governance into one extensible ecosystem for reproducible, transparent and
scalable genomic science.

**First commercial product: SIRALOOM Germline Variant Interpretation.** It covers
germline SNVs and small indels from VCF. It is the platform's foundational
capability and initial market entry, not its limit. See
[`docs/PLATFORM_VISION.md`](docs/PLATFORM_VISION.md) for the permanent strategic
direction.

## Platform at a glance

```text
                          SIRALOOM Platform
 ┌──────────────────────────────────────────────────────────────────────┐
 │ Identity (built-in · OIDC SSO · hosted) · RBAC · multi-organization  │
 │ Cases · specimens · artifact storage with SHA-256 integrity          │
 │ Scientific resource registry · qualification · approval              │
 │ Workflow orchestration · pinned toolchain execution profiles         │
 │ Evidence governance · human review · reporting & sign-out            │
 │ Audit hash-chain · provenance · reanalysis · licensing               │
 └──────────────────────────────────────────────────────────────────────┘
        ▲                        ▲                         ▲
 Germline Variant        (future) CNV / SV,         (future) Somatic,
 Interpretation          mito, repeat expansions    PGx, cohorts
 — first product —
```

Germline Variant Interpretation runs these steps:

1. VCF intake and validation
2. Reference-aware normalization
3. Canonical variant identity
4. Annotation
5. Population context (global and Middle Eastern)
6. Phenotype (HPO), pedigree and literature evidence
7. ACMG/AMP and ClinGen-aware assessment
8. Human review and reportability
9. Confirmation and secondary-finding governance
10. Signed clinical and analytical reports
11. Audit and provenance export

## Install at a laboratory (single server)

```bash
tar -xzf siraloom-<version>.tar.gz && cd siraloom-<version>
sudo ./siraloomctl load images/siraloom-images-<version>.tar.gz   # air-gapped sites
sudo ./siraloomctl install
```

Then open `https://<server>/setup`. The full guide is
[`docs/product/INSTALLATION_GUIDE.md`](docs/product/INSTALLATION_GUIDE.md).

| | |
|---|---|
| Packaged deployment | `deploy/compose/`: Caddy TLS proxy, PostgreSQL, Redis, API, scientific worker, scheduler, web |
| Operations | `siraloomctl`: install, doctor, backup, restore, upgrade, license; `siraloom` CLI inside the API container |
| Identity | `AUTH_PROVIDER=local` (built-in accounts), `oidc` (Keycloak, Entra ID, ADFS, Okta), or `firebase` (hosted) |
| Licensing | Offline Ed25519-signed installation licenses; see [`docs/product/LICENSING_AND_RELEASES.md`](docs/product/LICENSING_AND_RELEASES.md) |
| Releases | Tag `vX.Y.Z` to build images and the customer bundle (`.github/workflows/release.yml`) |

## Development

| Layer | Stack |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL, Celery + Redis |
| Scientific worker | Pinned BCFtools/HTSlib/SAMtools execution profiles (`configs/bioinformatics/profiles`) |
| Frontend | Next.js 15, React 19, TypeScript; English and Arabic (RTL) |

```bash
uv sync --locked --extra dev
DATABASE_URL=sqlite:///./dev.db REDIS_URL=redis://localhost:6379/0 uv run pytest -q
cd frontend && npm ci && npm run test:session && npm run build
```

Local stack: `docker compose up` (see `docs/development.md`). Set
`NEXT_PUBLIC_SIRALOOM_API_BASE=http://localhost:8000/api/v1` for split-origin
frontend development.

### Repository map

| Path | Contents |
|---|---|
| `backend/app/platform` | Platform kernel: module registry, licensing, version |
| `backend/app/auth` | Identity providers and authorization |
| `backend/app/{domain,application,workflows,acmg,evidence,adapters}` | Germline Variant Interpretation science and workflow |
| `backend/app/api/v1` | REST API (`/api/v1/platform` describes the installation) |
| `frontend/` | Web application (runtime-configured; one image for all installations) |
| `deploy/` | Customer installation bundle and release build |
| `docs/` | Vision, product, architecture, validation and clinical documentation (`docs/history` holds milestone records) |

## Clinical-use boundary

SIRALOOM provides decision support for qualified laboratory professionals.
Classification, reportability and sign-out are explicit, audited human decisions.
SIRALOOM is not a regulatory-cleared diagnostic device. Each laboratory must
validate each module for its intended assay before clinical use. The current
evidence status is tracked in [`docs/PHASE1_RELEASE_STATUS.md`](docs/PHASE1_RELEASE_STATUS.md)
and [`docs/PHASE1_ACCEPTANCE_MATRIX.md`](docs/PHASE1_ACCEPTANCE_MATRIX.md).
