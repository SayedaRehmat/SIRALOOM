# Keeping scientific resources current

## Release cycles

| Resource | Publisher cycle | SIRALOOM reminder after |
|---|---|---|
| ClinVar VCV XML | monthly | 31 days |
| OMIM genemap2.txt (licensed) | continuous; labs refresh monthly | 31 days |
| HGMD Professional (licensed) | quarterly | 92 days |
| ClinGen specifications, gene-disease validity, variant assertions | continuous | 31 days |
| HPO / HPO annotations | every one to two months | 62 days |
| Ensembl VEP + cache (+ plugin data) | two to three releases a year | 183 days |
| gnomAD, reference assemblies | no fixed cycle (new releases are announced) | not monitored |

The daily `siraloom.check_resource_currency` task notifies organization administrators, laboratory
directors and bioinformaticians once per cycle when an active resource is older than this
(`backend/app/domain/resource_currency.py`).

## What an update does and does not change

1. The laboratory registers the new release as a new version of the same resource identity (same
   name, provider, type, build), stages it from laboratory storage, and qualifies it. Qualification
   checks the publisher checksum or the recorded derivation, parses the file (ClinVar index, OMIM
   layout, HGMD header, VEP runtime and every plugin file by SHA-256), and requires the recorded
   licence for licensed sources.
2. The director approves and activates it. The previous version becomes SUPERSEDED.
3. **Completed analyses never change.** Each analysis froze the exact resource versions, checksums and
   qualification ids it ran with; its report prints them.
4. Activation raises **reanalysis candidates** for analyses run with the earlier version, starting at the
   earliest affected step (reference → normalize; VEP/predictors → annotate; gnomAD → population;
   ClinVar/OMIM/HGMD/ClinGen gene-disease → evidence; ClinGen specification → ACMG). The reanalysis
   inbox shows which cases are affected; a reanalysis is a new analysis version with its own review.
5. New analyses use the newly active version.

## Derived indexes after a SIRALOOM upgrade

Some resources are queried through a derived index built at qualification (ClinVar). When an upgrade
changes the index format, `siraloom.prepare_derived_resource_indexes` (every 6 hours, and on demand)
rebuilds the index of each active resource outside patient analyses and audits it. A ClinVar index
build takes about an hour for a full monthly release on 4 vCPU (index schema 3).

## Format changes by publishers

Adapters read the published layouts (OMIM `genemap2.txt` header columns, HGMD VCF INFO declarations,
ClinVar VCV XML elements, gnomAD INFO fields, VEP plugin outputs). Qualification parses the staged file
and blocks activation with a named reason if the layout changed, so a format change surfaces at
onboarding rather than as missing evidence in a case.
