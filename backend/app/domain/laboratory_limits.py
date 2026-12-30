"""Every number in SIRALOOM that decides something about a patient, and where it comes from.

A laboratory must be able to answer one question about any limit in its software: **who chose this, and on what
evidence?** This module answers it in one place. Nothing here is a hidden constant: each limit says whether a published
standard fixes its value, or whether the standard puts the value on the laboratory and SIRALOOM only carries a default
until a person sets one.

**The two standards that govern the second kind** say it plainly, and neither publishes a number:

* **ACMG, next-generation sequencing for constitutional variants, 2021 revision** (Rehder et al., Genet Med 23:1399,
  PMID 33927380, doi:10.1038/s41436-021-01139-4): a laboratory validates its own pipeline and **establishes and reports a
  limit of detection for each type of variant it reports**.
* **ACMG, chromosomal microarray analysis, 2021 revision** (Shao et al., Genet Med 23:1818, PMID 34131312,
  doi:10.1038/s41436-021-01214-w): the limits, rules and parameters for detecting a mixture of cell lines are
  **determined by each laboratory's own validation**, because they depend on the platform, the sample and the change.
* **AMP and CAP, validating next-generation sequencing bioinformatics pipelines** (Roy et al., J Mol Diagn 20:4,
  PMID 29154853, doi:10.1016/j.jmoldx.2017.11.003): seventeen recommendations for validating and monitoring a pipeline,
  including that its thresholds are validated by the laboratory that uses it.

So a default here is **not** a validation, and the program says so wherever it shows one. `docs/validation/
LIMITS_AND_THEIR_STANDARDS.md` holds the same table for people who do not read code.
"""
from __future__ import annotations

from dataclasses import dataclass

#: The standard that fixes a value itself.
GUIDELINE = "fixed by a published standard"
#: The standard that puts the value on the laboratory. SIRALOOM's default stands until the laboratory sets its own.
LABORATORY = "the laboratory must establish it; the default is only a starting point"
#: A number about how the program is used, not about a patient (how many rows to print, how large a file may be).
HOUSEKEEPING = "not about a patient"

ACMG_NGS_2021 = ("ACMG, next-generation sequencing for constitutional variants, 2021 revision (Rehder 2021, "
                 "PMID 33927380): the laboratory establishes and reports the limit of detection of each variant type")
ACMG_CMA_2021 = ("ACMG, chromosomal microarray analysis, 2021 revision (Shao 2021, PMID 34131312): the laboratory's own "
                 "validation determines the limits for a mixture of cell lines")
AMP_CAP_2018 = ("AMP and CAP, validating NGS bioinformatics pipelines (Roy 2018, PMID 29154853): the laboratory "
                "validates and monitors the thresholds of its pipeline")


@dataclass(frozen=True)
class Limit:
    """One number, and its answer to "who chose this?"."""

    key: str
    name: str
    default: float | int
    kind: str                  # GUIDELINE, LABORATORY or HOUSEKEEPING
    source: str                # the standard, guideline or publication
    measured_on: str = ""      # what SIRALOOM measured, when the laboratory has not set its own
    set_by_laboratory: str = ""  # how a laboratory sets it, when it can
    #: The range a laboratory may set the value in. Outside it a number is not a validation but a mistake: a share of
    #: cells of 0, a read depth of 1. The range is this program's guard, not a standard; no standard publishes one.
    low: float | int | None = None
    high: float | int | None = None
    #: Where the laboratory sets it: "LIMITS" for the limits page, the name of the lane policy that owns it, or "" when
    #: nothing reads a laboratory's value yet and the default stands.
    set_in: str = ""

    @property
    def is_a_validation(self) -> bool:
        return self.kind == GUIDELINE

    @property
    def whole_number(self) -> bool:
        return isinstance(self.default, int) and not isinstance(self.default, bool)

    def check(self, value: float | int) -> float | int:
        """The value as it would be stored. Raises ValueError with a sentence a person can read."""
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{self.name} must be a number")
        if self.low is None or self.high is None:
            raise ValueError(f"{self.name} cannot be set here")
        if not self.low <= value <= self.high:
            raise ValueError(f"{self.name} must be between {self.low} and {self.high}")
        return int(value) if self.whole_number else round(float(value), 6)


LIMITS: tuple[Limit, ...] = (
    # --- values a published standard fixes -------------------------------------------------------------------------
    Limit("cnv.common_frequency", "A copy number is common in the population", 0.01, GUIDELINE,
          "ACMG/ClinGen technical standard for copy-number variants (Riggs 2020, PMID 31690835): "
          "\"documented in >1% of the population\" scores as benign (4O)"),
    Limit("cnv.large_part_of_protein", "A deletion removes a large part of the protein", 0.10, GUIDELINE,
          "ClinGen Sequence Variant Interpretation PVS1 decision tree (Abou Tayoun 2018, PMID 30192042)"),
    Limit("mito.homoplasmic_from", "All copies carry the variant (homoplasmy)", 0.95, GUIDELINE,
          "gnomAD mitochondrial release (Laricchia 2022, PMID 35074858) and the ClinGen rules for mitochondrial DNA "
          "(McCormick 2020, PMID 32906214) call 95% and above homoplasmic"),
    Limit("mito.minimum_level", "The lowest heteroplasmy SIRALOOM reads without a laboratory's own limit", 0.10, GUIDELINE,
          "ACGS best practice guidelines for the molecular diagnosis of mitochondrial disease (ratified November 2020): "
          "detection to at least 10% heteroplasmy matters for some variants and sample types, and the limit must be "
          "stated; gnomAD publishes mitochondrial variants from 10% upward (Laricchia 2022, PMID 35074858), below which "
          "nuclear copies of mitochondrial DNA (NUMTs) imitate a low heteroplasmy",
          set_by_laboratory="Settings, Interpretation, Mitochondrial interpretation: the lowest level the laboratory "
                            "validated, which ACMG 2021 (PMID 33927380) requires it to establish and report",
          low=0.01, high=0.5, set_in="MITOCHONDRIAL_INTERPRETATION"),
    Limit("rearrangement.small_part", "A rearrangement removes a large part of the protein", 0.10, GUIDELINE,
          "ClinGen Sequence Variant Interpretation PVS1 decision tree (Abou Tayoun 2018, PMID 30192042)"),
    Limit("rearrangement.common_frequency", "A rearrangement is common in the population", 0.01, GUIDELINE,
          "the same 1% as the copy-number standard (Riggs 2020, PMID 31690835)"),
    Limit("snv.benign_frequency", "A small variant is too common to be interpreted (BA1)", 0.05, GUIDELINE,
          "ACMG/AMP 2015 criterion BA1 (Richards 2015, PMID 25741868)"),

    # --- values the standards put on the laboratory ------------------------------------------------------------------
    Limit("chromosome.smallest_share", "The smallest share of changed cells that may carry a class", 0.20, LABORATORY,
          ACMG_CMA_2021,
          measured_on="Dilutions of trisomy 21 measured on public genomes: nothing reported at 5%, unsettled at 10-15%, "
                      "changed at 20% and above (docs/validation/CHROMOSOMES_PUBLIC_2026-12-28.md)",
          set_by_laboratory="Settings, Interpretation, Chromosome number interpretation: the lowest share of cells the "
                            "laboratory's own method detects, from its own dilution series",
          low=0.01, high=0.5, set_in="CHROMOSOME_NUMBER_INTERPRETATION"),
    Limit("chromosome.whole", "How near a whole number of copies counts as all cells", 0.15, LABORATORY,
          ACMG_CMA_2021,
          measured_on="3,202 public genomes: the X of a woman reads about 1.9 copies, so a narrower band would call "
                      "ordinary samples mosaic (docs/validation/CHROMOSOMES_PUBLIC_2026-12-28.md)",
          low=0.02, high=0.5, set_in="LIMITS",
          set_by_laboratory="Settings, Limits"),
    Limit("chromosome.noise", "Depth differences below this are noise, not a change", 0.10, LABORATORY, AMP_CAP_2018,
          measured_on="3,202 public genomes read with no chromosome wrongly called",
          low=0.01, high=0.5, set_in="LIMITS",
          set_by_laboratory="Settings, Limits"),
    Limit("chromosome.many_changed", "So many changed chromosomes point at the sample, not the patient", 3, LABORATORY,
          AMP_CAP_2018, measured_on="3,202 public genomes: no ordinary sample reached three",
          low=2, high=10, set_in="LIMITS",
          set_by_laboratory="Settings, Limits"),
    Limit("identity.trio_error_rate", "Mendelian errors above this mean the family does not fit", 0.05, LABORATORY,
          ACMG_NGS_2021,
          measured_on="100 public families: a real family stayed under 0.68% and an unrelated father began at 1.73%, "
                      "so a limit near 1% separates every one (docs/validation/SNV_FAMILIES_2026-12-28.md). The 5% "
                      "fallback misses three of a hundred exchanged fathers",
          set_by_laboratory="Settings, Limits, or max_trio_error_rate with the sample-identity request",
          low=0.001, high=0.5, set_in="LIMITS"),
    Limit("identity.heterozygous_outside_band", "Heterozygous calls outside 0.3-0.7 that still count as clean", 0.12,
          LABORATORY, ACMG_NGS_2021,
          measured_on="297 clean public genomes (DRAGEN): median 6.54%, worst 10.18%; one HG002 genome (DeepVariant) "
                      "gave 3.6% (docs/validation/SNV_FAMILIES_2026-12-28.md)",
          set_by_laboratory="Settings, Limits, or max_het_outlier_rate with the sample-identity request",
          low=0.01, high=0.5, set_in="LIMITS"),
    Limit("identity.homozygous_alt_low", "Homozygous-alternate calls below 0.9 that still count as clean", 0.12,
          LABORATORY, ACMG_NGS_2021,
          measured_on="297 clean public genomes (DRAGEN): median 5.91%, worst 9.13%; one HG002 genome (DeepVariant) "
                      "gave 1.0% (docs/validation/SNV_FAMILIES_2026-12-28.md)",
          set_by_laboratory="Settings, Limits, or max_hom_alt_low_rate with the sample-identity request",
          low=0.01, high=0.5, set_in="LIMITS"),
    Limit("identity.same_person", "Agreement at which two files are the same person", 0.90, LABORATORY, ACMG_NGS_2021,
          measured_on="297 public genomes: the same file twice 100%, a parent 79%, a stranger 65% "
                      "(docs/validation/SNV_FAMILIES_2026-12-28.md). A genotype fingerprint is a screen; the reference "
                      "method is a separate identity assay",
          set_by_laboratory="Settings, Limits. A screen either way: the laboratory confirms identity by its own accredited method",
          low=0.5, high=1.0, set_in="LIMITS"),
    Limit("gene_copies.most_copies", "The most copies of one gene SIRALOOM reads from a file", 12, LABORATORY,
          AMP_CAP_2018,
          measured_on="3,202 public genomes: the most seen was far below this; a higher number means the caller or the "
                      "file is wrong (docs/validation/GENE_COPIES_TRIOS_2026-12-28.md)",
          low=4, high=30, set_in="LIMITS",
          set_by_laboratory="Settings, Limits"),
    Limit("cnv.population_coverage", "How much of a call one population variant must cover to count as the same", 0.8,
          LABORATORY, AMP_CAP_2018,
          measured_on="SIRALOOM's own choice, kept because the copy-number standard (Riggs 2020) scores a partial "
                      "overlap by judgment and publishes no share",
          low=0.1, high=1.0, set_in="LIMITS",
          set_by_laboratory="Settings, Limits"),
    Limit("cnv.catalog_overlap", "How much of a call and of a catalog record must be shared to show the record", 0.5,
          LABORATORY, AMP_CAP_2018,
          measured_on="half of each is the convention public comparisons of structural variants use; DGV and DECIPHER "
                      "publish no share, and these records are shown to a reviewer, never scored",
          low=0.1, high=1.0, set_in="LIMITS",
          set_by_laboratory="Settings, Limits"),
    Limit("rearrangement.common_junction", "A junction this common in the population is an artifact", 0.0001, LABORATORY,
          AMP_CAP_2018,
          measured_on="51 public genomes with gnomAD-SV (docs/validation/REARRANGEMENT_POPULATION_2026-12-27.md)",
          low=1e-06, high=0.01, set_in="LIMITS",
          set_by_laboratory="Settings, Limits"),
    Limit("rearrangement.same_place", "Two callers place one insertion this far apart", 50, LABORATORY, AMP_CAP_2018,
          measured_on="the repeated ends of a mobile element; measured against four known insertions "
                      "(docs/validation/MOBILE_ELEMENTS_2026-12-27.md)",
          low=1, high=1000, set_in="LIMITS",
          set_by_laboratory="Settings, Limits"),
    Limit("repeats.short_read", "A read of this length cannot span a longer repeat", 150, LABORATORY, AMP_CAP_2018,
          measured_on="the read length of the laboratory's own sequencing, not a judgment: 150 bases is the usual "
                      "Illumina read",
          low=50, high=1000, set_in="LIMITS",
          set_by_laboratory="Settings, Limits"),
    Limit("identity.least_sites", "Fewest sites before the allele-balance screen says anything", 1000, LABORATORY,
          AMP_CAP_2018, measured_on="below this the share is too unsteady to compare with a limit",
          low=100, high=100000, set_in="LIMITS",
          set_by_laboratory="Settings, Limits"),
    Limit("identity.least_depth", "Lowest read depth a site must have for the allele-balance screen", 20, LABORATORY,
          ACMG_NGS_2021,
          measured_on="below 20 reads the share of alternate reads moves too much by chance",
          set_by_laboratory="the laboratory's own minimum depth, which ACMG 2021 requires it to establish",
          low=5, high=200, set_in="LIMITS"),
)

BY_KEY: dict[str, Limit] = {limit.key: limit for limit in LIMITS}


def default(key: str) -> float | int:
    """The default of a limit. The lanes read their constants from here, so there is one place to look."""
    return BY_KEY[key].default


def unvalidated_note(key: str) -> str:
    """What to print beside a value the laboratory has not set itself."""
    limit = BY_KEY[key]
    if limit.kind == GUIDELINE:
        return f"{limit.source}"
    return ("the default of the program, not a laboratory's validation. " + limit.source)
