# Browser checks (Playwright)

Run against a running installation (API, worker on `celery,bioinformatics.bcftools.1_25`, beat, web).

- `ui.cjs` — signs in, captures every application page in English and Arabic, reports console errors and untranslated English sentences in the Arabic view.
- `flow.cjs` — administrator invites a laboratory director; the director accepts, approves a caller-pipeline and classification-scope policy, and runs case intake.
- `case.cjs` — case → specimen → VCF upload → validation → ready check → workspace.

Environment: `BASE` (web URL), `OUT` (screenshot folder), `VCF` (input file), `SAMPLE` (VCF sample name).
