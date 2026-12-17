"""Whole-file check of the normalized variants, taken in the single pass that builds the manifest.

Some properties of a file exist only across all of its records: two records that normalize to the
same variant, records out of position order, alleles a downstream tool cannot read. Checked one
batch at a time, these surfaced hours into a whole genome on the validation laboratory (N10, N21).
Tallied here, in the pass over the normalized file that already happens minutes after the start,
they surface at once, and the exact counts become what every later step is reconciled against.

Only the variants at the current position are held in memory: the normalized file is
position-sorted, so two records that are the same variant are adjacent.
"""

from __future__ import annotations

import re
from collections import Counter

from backend.app.domain.variant_identity import canonical_key

WHOLE_FILE_CHECK_VERSION = "1"
_ALLELE = re.compile(r"^[ACGTN]+$")
# Alleles longer than this are listed (not failed): legitimate, but slow for some tools.
LONG_ALLELE_LENGTH = 1000
_EXAMPLES = 10


class WholeFileCheckError(ValueError):
    def __init__(self, message: str, code: str, details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.details = details or {}


class WholeFileTally:
    """Feed every normalized variant in file order; ``result()`` gives exact whole-file counts."""

    def __init__(self) -> None:
        self.records = 0
        self.distinct = 0
        self.duplicates = 0
        self.duplicate_examples: list[str] = []
        self.contigs: Counter[str] = Counter()
        self._finished_contigs: set[str] = set()
        self._last: tuple[str, int] | None = None
        self._keys_at_position: set[str] = set()
        self.unsorted_examples: list[str] = []
        self.invalid_alleles = 0
        self.invalid_allele_examples: list[str] = []
        self.long_alleles = 0
        self.long_allele_examples: list[str] = []

    def add(self, genome_build: str, chromosome: str, position: int, reference: str, alternate: str) -> None:
        self.records += 1
        self.contigs[chromosome] += 1
        if self._last is not None:
            last_chrom, last_pos = self._last
            if chromosome != last_chrom:
                self._finished_contigs.add(last_chrom)
                if chromosome in self._finished_contigs and len(self.unsorted_examples) < _EXAMPLES:
                    self.unsorted_examples.append(f"{chromosome}:{position} (chromosome seen earlier)")
            elif position < last_pos and len(self.unsorted_examples) < _EXAMPLES:
                self.unsorted_examples.append(f"{chromosome}:{position} after {last_pos}")
        if (chromosome, position) != self._last:
            self._last = (chromosome, position)
            self._keys_at_position = set()
        label = f"{chromosome}:{position} {reference}>{alternate}"
        if not (_ALLELE.match(reference.upper()) and _ALLELE.match(alternate.upper())):
            self.invalid_alleles += 1
            if len(self.invalid_allele_examples) < _EXAMPLES:
                self.invalid_allele_examples.append(label)
        longest = max(len(reference), len(alternate))
        if longest > LONG_ALLELE_LENGTH:
            self.long_alleles += 1
            if len(self.long_allele_examples) < _EXAMPLES:
                self.long_allele_examples.append(f"{chromosome}:{position} ({longest} bp)")
        key = canonical_key(genome_build, chromosome, position, reference, alternate)
        if key in self._keys_at_position:
            self.duplicates += 1
            if len(self.duplicate_examples) < _EXAMPLES:
                self.duplicate_examples.append(label)
        else:
            self._keys_at_position.add(key)
            self.distinct += 1

    def result(self) -> dict:
        return {
            "version": WHOLE_FILE_CHECK_VERSION,
            "records": self.records,
            "distinct_variants": self.distinct,
            "duplicate_records": self.duplicates,
            "duplicate_examples": self.duplicate_examples,
            "contigs": dict(self.contigs),
            "long_allele_records": self.long_alleles,
            "long_allele_examples": self.long_allele_examples,
            "invalid_allele_records": self.invalid_alleles,
            "invalid_allele_examples": self.invalid_allele_examples,
            "unsorted_examples": self.unsorted_examples,
        }

    def raise_for_unusable(self) -> None:
        """Stop now, with the reason, for a file no later step could use."""
        details = self.result()
        if self.unsorted_examples:
            raise WholeFileCheckError(
                "The normalized file is not in position order (" + "; ".join(self.unsorted_examples[:3]) + "). "
                "This is a SIRALOOM normalization fault, not a property of the delivered file.",
                code="NORMALIZED_VCF_UNSORTED",
                details=details,
            )
        if self.invalid_alleles:
            raise WholeFileCheckError(
                f"{self.invalid_alleles} normalized records carry alleles other than A/C/G/T/N ("
                + "; ".join(self.invalid_allele_examples[:3]) + ").",
                code="NORMALIZED_VCF_INVALID_ALLELE",
                details=details,
            )
