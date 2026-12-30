# Why a laboratory buys interpretation software, and what still stops it buying SIRALOOM

This document is about selling, not about code. It is written from what accreditation standards require of a clinical
laboratory, not from what a buyer says in a first meeting.

## 1. How a diagnostic laboratory actually decides

A laboratory director does not buy software because it has more features. They buy it because it removes work they are
accountable for and cannot avoid. Their accountability is written down:

- CAP's standards for next-generation sequencing (Aziz 2015, Arch Pathol Lab Med 139:481, PMID 25152313) make
  documentation, **validation**, quality assurance, **confirmatory testing**, exception logs, **monitoring of
  upgrades**, variant interpretation and reporting, incidental findings, data storage, **version traceability** and
  data-transfer confidentiality accreditation requirements. An inspector asks to see each one.
- ACMG's 2021 technical standard (Rehder 2021, Genet Med 23:1399, PMID 33927380) puts the validation of each variant
  type, and the limit of detection for each, on the laboratory.
- AMP and CAP's pipeline standard (Roy 2018, J Mol Diagn 20:4, PMID 29154853) gives seventeen recommendations for
  validating and monitoring exactly the kind of pipeline SIRALOOM is.
- ISO 15189 asks the same of laboratories outside the United States.

So the real question a buyer asks is not "can it call a copy number?" It is: **"after I buy this, how much work is left
before my inspector is satisfied, and how much of my risk does it carry?"**

A purchase is usually decided by four people, and each has a different question:

| Who | What they ask | What convinces them |
| --- | --- | --- |
| Laboratory director | Can I defend every reported result, and sign it? | Validation evidence, audit trail, a person in every decision |
| Senior scientist / bioinformatician | Will this slow my daily work? | Turnaround, batch work, no re-typing, export to the laboratory's systems |
| Quality manager | What do I show the inspector? | Documents: validation report, version traceability, change control, training records |
| Finance / owner | What does it cost, against what we pay now? | Price per case against the subscription they have, plus the staff hours saved |

## 2. The objections, and where SIRALOOM stands against each

1. **"I cannot use software I have not validated."** True, and no vendor can remove it. SIRALOOM's answer is to make
   validating it cheap: the analytical validation pack (see `VALIDATION_PACK.md`) runs reference material through the
   real pipeline and prints the validation report, with agreement, predictive value, repeatability and limit of
   detection per variant type, each with its confidence interval. **Built**, and in the app: the scientist writes the
   study in Settings, Validation; the director signs it there; an approved study can then be named as the validation
   that turns the analysis on. What the laboratory still supplies is the material and the signature.
2. **"Who is accountable when it is wrong?"** SIRALOOM never classifies alone: every lane proposes and a person
   decides, every decision is in the audit trail, and every lane is off until the director turns it on. **Built**, and
   it is the strongest thing we have against the cloud vendors, because it is also what the standards ask for.
3. **"My data cannot leave the hospital."** Self-hosted, one installation, no outbound call needed. **Built.** For
   laboratories under national data rules this alone decides the sale.
4. **"Will it fit my working day?"** This is where we are weakest and where a pilot will hurt: worklists, batch
   accessioning, re-analysis of old cases when a gene's evidence changes, and the laboratory's own report template.
   Partly built; a pilot laboratory will name the gaps better than we can guess them.
5. **"Will it talk to my LIMS?"** HL7 and FHIR export exist; a real integration with the laboratory's own system is
   still project work per customer. Expect to charge for it, not to promise it in the price.
6. **"Who trains my staff, and who answers at 2 a.m.?"** Not a coding task. Until there is a support commitment in
   writing, a cautious director will not put SIRALOOM on live cases, whatever the software does.

## 3. What to sell now, and in what order

- **Now: a paid validation pilot, not a license.** One laboratory, one lane (SNV/indel), their own reference material
  and their own confirmed cases, ending in a signed validation report they keep whatever they decide afterwards. It is
  the only thing a cautious laboratory will buy from an unknown vendor, it is the work they must do anyway, and it
  produces the reference customer everything else needs.
- **Next: the lanes they already pay another vendor for**, one at a time, each with its own validation study: copy
  numbers, then mitochondrial variants, then repeats.
- **Later: the price argument.** Per-case cloud interpretation is a recurring cost that grows with the laboratory. A
  self-hosted license is the argument only once there is evidence the laboratory trusts.

## 4. What no amount of building fixes

These are the user's decisions, not engineering tasks: the data licenses (MITOMAP, DECIPHER for commercial use), a
medical geneticist and a clinical pharmacist to sign off the cut-offs, regulatory advice for each country sold into
(in vitro diagnostic rules differ), a support commitment, and a first pilot laboratory willing to be named.
