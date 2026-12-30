# Several kinds of variants in one case

Workflows: `variant-v1` (SNV and indel), `cnv-v1` (copy number, `docs/product/COPY_NUMBER.md`), `mito-v1` (mitochondrial DNA,
`docs/product/MITOCHONDRIAL.md`), `gene-copies-v1` (duplicated genes: SMN1, alpha-globin, CYP21A2, GBA1, PMS2, `docs/product/GENE_COPIES.md`), `repeats-v1` (repeat expansions,
`docs/product/REPEAT_EXPANSIONS.md`) and `rearrangements-v1` (inversions, translocations, insertions, mobile elements, `docs/product/REARRANGEMENTS.md`)
and `chromosomes-v1` (missing and additional whole chromosomes, also mosaic, `docs/product/CHROMOSOMES.md`)
and `pgx-v1` (genes and medicines, HLA; it stores no variant and has no class, `docs/product/PHARMACOGENOMICS.md`).
All but the first are turned off until a laboratory has validated them.

Each kind of variant is a workflow of its own beside the SNV/indel workflow. A case can have one analysis of each kind;
they are reviewed separately and stand together in one signed report.

| Part | Where | Rule |
|---|---|---|
| List of workflows | `backend/app/platform/workflows.py` | Names the program, the licensed module and the kinds of variants. An unknown name is refused (HTTP 400; a stored analysis fails with the reason). It is never run as SNV/indel |
| Identity | `variants.variant_class`, `variants.end_position`, `span_canonical_key` | Two deletions with one start and different ends are two variants. Sequence variants are still stored once per position and alleles |
| Findings together | `backend/app/application/combined_findings.py` | Compares the newest finished SNV/indel and copy-number analyses of a case when asked. Nothing is stored; triage, review, "close all others" and the joined report read it |
| One report | `backend/app/reporting/joined.py`, table `report_analyses` | `joined_analysis_ids` when a report is made |

## Rules of a joined report

- All analyses belong to the same case, use the same reference genome, and are of different kinds.
- Each analysis must be ready for a report by itself: quality gate, approved classes, reportability, confirmation.
- The findings of all analyses are in `findings`; the headline, FHIR, HL7 and the comparison with the earlier report
  read that list. A finding of a further analysis has `analysis_id`.
- Quality, method, limitations and data versions of each further analysis are printed in its own section.
- Sign-out compares every analysis with the draft; a change in any of them stops the signature.
- The signature closes all analyses of the report.
- A new report cannot replace a signed one and leave out a kind of analysis that the signed one has.

A report about one analysis has the same content as before.

## Shared parts for a new kind

`backend/app/workflows/lane.py` runs a workflow in one transaction and hands over to people; `backend/app/review/entries.py` saves the
reviewer's criteria, keeps the history and derives the class; `frontend/components/lane-setting.tsx` is the switch in the settings.
`backend/app/workflows/known_changes.py` stores findings whose class is proposed as a whole, without criteria (duplicated genes, repeats, rearrangements, chromosome numbers).

`WorkflowDefinition.input_type` names the kind of file a workflow reads: a VCF, or for `gene-copies-v1` a `GENE_RESULT` (added with
`POST /cases/{id}/gene-copies/file` or `/entered`, checked at once). Each workflow refuses the other kind.

## What a new kind of variant still has to bring

1. Its workflow, entered in `WORKFLOWS`, and its module manifest with its own license feature.
2. A table for its own details (for example copy number, breakpoint uncertainty, heteroplasmy).
3. Its rules for the class. `acmg_*` tables hold criteria of the SNV/indel framework.
4. Its wording in the report, FHIR and HL7 (for copy number: `backend/app/cnv/report.py`).
5. The records the SNV/indel workflow sets aside (`STRUCTURAL_VARIANT_RECORDS`, `CNV_VARIANT_RECORDS`, ...) as input, and
   then the report sentence "were not interpreted" for those records.
6. Its name in the choice on the report page (`frontend/components/joined-analyses.tsx`).
7. A validation report before a laboratory can turn it on.

## Upgrade

Migration `0084_variant_lanes` adds two columns to `variants`, replaces its position rule with one for sequence variants
only, and adds `report_analyses`. On PostgreSQL the new index is built without locking the table; on a large laboratory
database this takes time and disk space. Make a backup first, as for every upgrade. Going back is refused once the
database holds other kinds of variants or joined reports.

**Before a patient sees a result of any of these lanes:** the files the laboratory must run are listed in
`docs/validation/FILES_NEEDED_FOR_VALIDATION.md`.
