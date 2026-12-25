# Browser checks (Playwright)

Run against a running installation (API, worker on `celery,bioinformatics.bcftools.1_25,bioinformatics.bcftools.1_25.files`, beat, web).

- `ui.cjs` — signs in, captures every application page in English and Arabic, reports console errors and untranslated English sentences in the Arabic view.
- `flow.cjs` — administrator invites a laboratory director; the director accepts, approves a caller-pipeline and classification-scope policy, and runs case intake.
- `case.cjs` — case → specimen → VCF upload → validation → ready check → workspace.
- `every_control.cjs` — uses every button, list, field and link of a page as one user and reports controls that do nothing, refusals and page errors. For a test laboratory only.

Environment: `BASE` (web URL), `OUT` (screenshot folder), `VCF` (input file), `SAMPLE` (VCF sample name).
