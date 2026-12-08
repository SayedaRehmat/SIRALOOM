# SIRALOOM — Permanent Strategic Direction

> This document is the governing product direction for SIRALOOM. Architecture,
> product decisions, documentation, website messaging and every future module
> must align with it.

## Vision

SIRALOOM is a **unified, modular, infrastructure-independent genomic platform**
that laboratories deploy and operate **within their own infrastructure** — their
own compute, storage, data and resources — while also supporting hosted
deployments.

The platform integrates, in one extensible ecosystem for reproducible, transparent
and scalable genomic science:

- scientific intelligence and evidence governance;
- genomic data and scientific-resource management;
- bioinformatics execution and workflow orchestration;
- laboratory operations (cases, specimens, review, reporting);
- governance: identity, authorization, provenance, audit and licensing.

Long-term ambition: a **comprehensive clinical genomics platform**, expanding
through scientifically qualified products and modules built on a shared
architecture, evidence governance, provenance and clinical workflow.

## SIRALOOM is the platform; products are modules

| Layer | What it is | Where it lives |
|---|---|---|
| **SIRALOOM Platform** | Shared services every product uses: tenancy and identity, role-based authorization, cases and specimens, artifact storage and integrity, scientific resource registry, workflow orchestration, toolchain execution profiles, evidence governance, human review, reporting and sign-out, audit and provenance, licensing | `backend/app/platform`, `backend/app/auth`, `backend/app/infrastructure`, `backend/app/application` |
| **Product modules** | Scientifically scoped products with their own intended use, required resources, validation evidence and license feature | Declared with `ModuleManifest` (`backend/app/platform/modules.py`); external modules register via the `siraloom.modules` entry point |

**First commercial product:** *SIRALOOM Germline Variant Interpretation* —
germline SNV and small-indel interpretation from VCF. It is the foundational
capability and initial market entry, **not the definition or limit of SIRALOOM**.

Messaging rule: always present SIRALOOM as the platform and Germline Variant
Interpretation as its first product ("SIRALOOM — Germline Variant Interpretation",
never "SIRALOOM Variant" as the platform name).

## Architectural principles

1. **Infrastructure independence.** Every capability runs on a single Linux server
   or a customer cluster with no dependency on SIRALOOM-operated or third-party
   cloud services. Hosted (SaaS) deployment is a configuration, not a fork.
2. **Data stays with the laboratory.** Patient data, references and resource packs
   live on laboratory-controlled storage. External resources are disabled by
   default and enabled only through governed configuration.
3. **Bring your own identity.** Built-in accounts, or the institution's own OIDC
   identity provider. Authorization (organization, membership, role) is always
   SIRALOOM-governed and audited.
4. **Qualified science.** Tools run in pinned, qualified execution profiles;
   scientific resources are versioned, checksummed, qualified and approved before
   use; every result carries provenance.
5. **Humans decide.** Automated evidence is decision support. Classification,
   reportability and sign-out are explicit, audited human decisions.
6. **Honest claims.** SIRALOOM never claims clinical validation or regulatory
   clearance it does not have. Each laboratory validates each module for its assay.
7. **Offline-capable commercial model.** Installations are licensed with offline,
   signed license files; an expired license never blocks access to existing records.

## Module roadmap (direction, not commitment)

1. Germline SNV / small-indel interpretation (VCF) — *first product*
2. Primary/secondary analysis orchestration (FASTQ → BAM/CRAM → VCF)
3. Copy-number and structural variant interpretation
4. Mitochondrial and repeat-expansion interpretation
5. Somatic / tumour interpretation
6. Pharmacogenomics
7. Population and research cohort analytics

Each new module must declare intended use, limitations, required resource kinds,
qualification evidence and license feature before it can be offered commercially.
