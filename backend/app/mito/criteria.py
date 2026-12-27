"""ACMG/AMP criteria for mitochondrial DNA: McCormick et al. 2020 (PMID 32906214), approved by ClinGen (GN015, version 1.0).

Seven criteria of 2015 do not apply (PM1, PM3, PP2, PP5, BP1, BP3, BP6) and the strengths of others differ. The rules that
combine the criteria are those of 2015.
"""
from __future__ import annotations

from dataclasses import dataclass

from backend.app.acmg.engine import ACMGEngine, CriterionAssessment
from backend.app.mito.genome import PROTEIN, RRNA, TRNA

FRAMEWORK, FRAMEWORK_VERSION = "ACMG/AMP mtDNA", "2020"
SPECIFICATION_ID, SPECIFICATION_VERSION = "GN015", "1.0"
REFERENCE = "McCormick et al. 2020, Hum Mutat 41:2028-2057 (PMID 32906214)"
ALONE, VERY_STRONG, STRONG, MODERATE, SUPPORTING = "STANDALONE", "VERY_STRONG", "STRONG", "MODERATE", "SUPPORTING"
BENIGN_ALONE, BENIGN_STRONG, RARE = 0.01, 0.005, 0.00002       # shares of people


@dataclass(frozen=True)
class Criterion:
    code: str
    text: str
    strengths: tuple[str, ...]            # the first one is suggested
    kinds: tuple[str, ...] = (PROTEIN, TRNA, RRNA)

    @property
    def direction(self) -> str:
        return "BENIGN" if self.code.startswith("B") else "PATHOGENIC"


_SVI = (MODERATE, VERY_STRONG, STRONG, SUPPORTING)
CRITERIA = {c.code: c for c in (
    Criterion("PVS1", "Loss of the protein: new stop, shift of the reading frame, or loss of a whole gene", (STRONG, VERY_STRONG, MODERATE, SUPPORTING)),
    Criterion("PS1", "Same amino acid change as a variant known to cause disease", (STRONG,), (PROTEIN,)),
    Criterion("PS2", "New in the patient; the whole mitochondrial genome of the mother was sequenced", _SVI),
    Criterion("PS3", "Damage shown in cybrid cells or single muscle fibers", (SUPPORTING,)),
    Criterion("PS4", "Seen in unrelated patients: 2 of different top-level haplogroups supporting, 4 moderate, 16 strong", (SUPPORTING, MODERATE, STRONG)),
    Criterion("PM2", "Rare: less than 1 in 50,000 people", (SUPPORTING,)),
    Criterion("PM4", "Changes the length of the protein without a shift of the reading frame", (MODERATE,), (PROTEIN,)),
    Criterion("PM5", "Another change of the same amino acid (moderate), or of the same base of a tRNA or rRNA (supporting), is known to cause disease",
              (MODERATE, SUPPORTING)),
    Criterion("PM6", "New in the patient; the mother was tested for this variant only", (SUPPORTING, MODERATE, STRONG, VERY_STRONG)),
    Criterion("PP1", "In the maternal family the level follows the disease: 2 to 4 relatives supporting, 5 or more moderate", (SUPPORTING, MODERATE)),
    Criterion("PP3", "Predicted to be damaging: APOGEE for proteins; MitoTIP and HmtVAR for tRNA", (SUPPORTING,), (PROTEIN, TRNA)),
    Criterion("PP4", "Respiratory chain enzyme activity below 20 % and other causes excluded", (SUPPORTING,)),
    Criterion("BA1", "More than 1 % of people, or marker of the patient's own top-level haplogroup", (ALONE,)),
    Criterion("BS1", "0.5 % to 1 % of people", (STRONG,)),
    Criterion("BS2", "A healthy adult has a higher level than a patient: in the same tissue strong, in another tissue supporting", (STRONG, SUPPORTING)),
    Criterion("BS3", "No damage in cybrid cells or single muscle fibers", (SUPPORTING,)),
    Criterion("BS4", "Does not follow the disease in the family, or the disease comes from the father's side", (STRONG,)),
    Criterion("BP2", "The patient has another mitochondrial variant that is confirmed to cause disease", (SUPPORTING,)),
    Criterion("BP4", "Predicted to be harmless: APOGEE for proteins; MitoTIP and HmtVAR for tRNA", (SUPPORTING,), (PROTEIN, TRNA)),
    Criterion("BP5", "A variant of a nuclear gene explains the disease", (SUPPORTING,)),
    Criterion("BP7", "Does not change the amino acid", (SUPPORTING,), (PROTEIN,)))}
ONE_OF = (("PS2", "PM6"), ("PM2", "BS1", "BA1"), ("PP3", "BP4"), ("PS3", "BS3"), ("PP1", "BS4"))


class CriterionError(ValueError):
    pass


def judge(entries: list[tuple[str, str]], kinds: set[str]) -> tuple[str, bool]:
    """(class, whether criteria for and against stand side by side). Then the class is uncertain until a person settles it."""
    codes = [code for code, _ in entries]
    for code, strength in entries:
        criterion = CRITERIA.get(code)
        if criterion is None:
            raise CriterionError(f"{code} does not apply to mitochondrial DNA")
        if strength not in criterion.strengths:
            raise CriterionError(f"{code} cannot have the strength {strength.replace('_', ' ').lower()} for mitochondrial DNA")
        if kinds and not kinds & set(criterion.kinds):
            raise CriterionError(f"{code} does not apply to this kind of gene")
        if codes.count(code) > 1:
            raise CriterionError(f"{code} is entered twice")
        if code == "PM5" and strength == MODERATE and kinds and PROTEIN not in kinds:
            raise CriterionError("PM5 is supporting for a tRNA or rRNA")
    for group in ONE_OF:
        both = [c for c in group if c in codes]
        if len(both) > 1:
            raise CriterionError(f"Only one of {', '.join(both)} can be true")
    if not entries:
        return "VUS", False
    result = ACMGEngine().classify([CriterionAssessment(criterion=c, strength=s, direction=CRITERIA[c].direction) for c, s in entries])
    return result.classification, result.state == "REQUIRES_REVIEW"
