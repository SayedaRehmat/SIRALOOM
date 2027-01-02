from __future__ import annotations

import hashlib
import json
import math
import os
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from backend.app.domain.resource_source_contract import ResourceExecutionContract


class SecondaryPopulationProviderError(RuntimeError):
    pass


@dataclass(frozen=True)
class SecondaryPopulationObservation:
    population_level: str
    population_code: str
    population_label: str
    allele_count: int | None
    allele_number: int | None
    allele_frequency: float | None
    homozygote_count: int | None = None
    availability: str = "AVAILABLE"
    quality_status: str = "PROVIDER_DERIVED"
    source_record_id: str | None = None
    request_fingerprint: str | None = None
    response_sha256: str | None = None
    request_metadata: dict | None = None
    observed_at: str | None = None


class LocalTabixSecondaryPopulationProvider:
    """Governed tabix VCF adapter; dataset-specific INFO mappings are contract-bound."""

    supported_providers = frozenset({"1000GENOMES", "TOPMED", "MIDDLE_EAST", "INTERNAL_LAB_POPULATION"})

    def __init__(self, provider_id, vcf_path, info_fields, population_code, population_label, executable="tabix", contig_policy="EXACT"):
        self.provider_id = provider_id
        self.vcf_path = vcf_path
        self.info_fields = dict(info_fields)
        self.population_code = population_code
        self.population_label = population_label
        self.executable = executable
        self.contig_policy = contig_policy
        self._names = None

    @classmethod
    def from_execution_contract(cls, contract: ResourceExecutionContract):
        provider = str(contract.provider_id or "").upper()
        if provider not in cls.supported_providers:
            raise SecondaryPopulationProviderError(f"Unsupported secondary population provider {contract.provider_id!r}.")
        if not contract.provider_version:
            raise SecondaryPopulationProviderError(f"{provider} execution contract must declare a dataset version.")
        if contract.access_method not in {"LOCAL", "FILE", "LOCAL_ONLY"}:
            raise SecondaryPopulationProviderError(f"{provider} secondary population requires LOCAL/FILE execution.")
        if not contract.location:
            raise SecondaryPopulationProviderError(f"{provider} secondary population has no VCF location.")
        toolchain = dict(contract.toolchain or {})
        fields = toolchain.get("info_fields")
        if not isinstance(fields, dict):
            raise SecondaryPopulationProviderError(f"{provider} execution contract must declare toolchain.info_fields.")
        fields = {str(k): str(v) for k, v in fields.items() if v not in (None, "")}
        contig_policy = str(toolchain.get("contig_policy") or "EXACT").upper()
        if contig_policy not in {"EXACT", "CHR_PREFIX"}:
            raise SecondaryPopulationProviderError(
                f"{provider} execution contract declares unsupported contig_policy {contig_policy!r}."
            )
        if not fields.get("AF") and not (fields.get("AC") and fields.get("AN")):
            raise SecondaryPopulationProviderError(f"{provider} execution contract must map AF or both AC and AN.")
        return cls(
            provider,
            contract.location,
            fields,
            str(toolchain.get("population_code") or "GLOBAL"),
            str(toolchain.get("population_label") or provider),
            str(toolchain.get("tabix_executable") or "tabix"),
            contig_policy,
        )

    def query_variant(self, variant):
        observations, _provenance = self.query_variant_with_provenance(variant)
        return observations

    def query_variant_with_provenance(self, variant):
        region = f"{self._contig(variant.chromosome)}:{variant.position}-{variant.position}"
        stdout = self._tabix([region], timeout=30)
        request_metadata = self._request(variant)
        request_fingerprint = _fingerprint(request_metadata)
        response_sha256 = hashlib.sha256(stdout.encode("utf-8")).hexdigest()
        observed_at = datetime.now(UTC).isoformat()
        found = self._observation(variant, stdout.splitlines(), request_metadata, request_fingerprint, response_sha256, observed_at)
        return ([found] if found else []), {
            "request_fingerprint": request_fingerprint,
            "response_sha256": response_sha256,
            "request_metadata": request_metadata,
            "observed_at": observed_at,
            "query_outcome": "MATCHED" if found else "NO_MATCH",
        }

    def query_many(self, variants):
        """(observations by position in ``variants``, unreadable records, provenance), with one reading of the file.

        One program start for each variant took days for a genome of five million variants.
        """
        if len(variants) == 1:
            try:
                rows, provenance = self.query_variant_with_provenance(variants[0])
            except SecondaryPopulationProviderError as exc:
                if not str(exc).startswith("Population"):   # the file or the program, not this one record
                    raise
                return {}, [str(exc)], {"request_fingerprint": _fingerprint(self._request(variants[0])), "response_sha256": None, "query_outcome": "UNREADABLE"}
            return ({0: rows[0]} if rows else {}), [], provenance
        with tempfile.NamedTemporaryFile("w", suffix=".regions", delete=False) as handle:
            handle.writelines(f"{c}\t{p}\t{p}\n" for c, p in sorted({(self._contig(v.chromosome), v.position) for v in variants}))
        try:
            stdout = self._tabix(["-R", handle.name], timeout=max(120, len(variants) // 10))
        finally:
            os.unlink(handle.name)
        by_place: dict[tuple[str, str], list[str]] = {}
        for line in dict.fromkeys(stdout.splitlines()):
            chrom, pos = line.split("\t", 2)[:2]
            by_place.setdefault((chrom, pos), []).append(line)
        requests = [self._request(v) for v in variants]
        response_sha256, observed_at = hashlib.sha256(stdout.encode("utf-8")).hexdigest(), datetime.now(UTC).isoformat()
        found, unreadable = {}, []
        for i, variant in enumerate(variants):
            lines = by_place.get((self._contig(variant.chromosome), str(variant.position)))
            if not lines:
                continue
            try:
                row = self._observation(variant, lines, requests[i], _fingerprint(requests[i]), response_sha256, observed_at)
            except SecondaryPopulationProviderError as exc:
                unreadable.append(f"{variant.chromosome}:{variant.position} {variant.reference}>{variant.alternate}: {exc}")
                continue
            if row:
                found[i] = row
        return found, unreadable, {"request_fingerprint": _fingerprint(requests), "response_sha256": response_sha256,
                                   "query_outcome": "MATCHED" if found else "NO_MATCH"}

    def _tabix(self, args, timeout):
        try:
            proc = subprocess.run([self.executable, self.vcf_path, *args], check=False, capture_output=True, text=True, timeout=timeout)
        except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
            raise SecondaryPopulationProviderError(f"{self.provider_id} tabix execution unavailable or timed out.") from exc
        from backend.app.adapters.tabix_result import why_it_failed

        if failure := why_it_failed(proc.returncode, proc.stderr):
            raise SecondaryPopulationProviderError(f"The file of {self.provider_id} could not be read: {failure}")
        return proc.stdout

    def _contig(self, chromosome):
        """The name of this chromosome in the file: laboratories write "chr1" or "1"."""
        if self.contig_policy != "CHR_PREFIX":
            return chromosome
        if self._names is None:
            self._names = set(self._tabix(["-l"], timeout=30).split())
        bare = chromosome.removeprefix("chr")
        choices = [chromosome, bare, f"chr{bare}", *(["MT", "chrMT"] if bare == "M" else [])]
        return next((name for name in choices if name in self._names), chromosome)

    def _request(self, variant):
        return {
            "provider_id": self.provider_id,
            "region": f"{variant.chromosome}:{variant.position}-{variant.position}",
            "reference": variant.reference,
            "alternate": variant.alternate,
            "info_fields": self.info_fields,
            "contig_policy": self.contig_policy,
        }

    def _observation(self, variant, lines, request_metadata, request_fingerprint, response_sha256, observed_at):
        for line in lines:
            fields = line.split("\t")
            if len(fields) < 8:
                continue
            chrom, pos, record_id, ref, alt = fields[:5]
            if not _contigs_match(chrom, variant.chromosome, self.contig_policy) or ref.upper() != variant.reference.upper():
                continue
            if pos != str(variant.position):
                continue
            alts = [x.upper() for x in alt.split(",")]
            if variant.alternate.upper() not in alts:
                continue
            index = alts.index(variant.alternate.upper())
            info = _parse_info(fields[7])
            ac = _array_int(info.get(self.info_fields.get("AC", "")), index)
            an = _scalar_int(info.get(self.info_fields.get("AN", "")))
            af_text = _array_value(info.get(self.info_fields.get("AF", "")), index)
            af = _parse_frequency(af_text)
            hom = _array_int(info.get(self.info_fields.get("HOM_ALT", "")), index)
            af = _validate_population_metrics(ac=ac, an=an, af=af, af_text=af_text)
            return SecondaryPopulationObservation(
                "SECONDARY", self.population_code, self.population_label, ac, an, af, hom,
                "AVAILABLE" if any(x is not None for x in (ac, an, af, hom)) else "NOT_AVAILABLE",
                "PROVIDER_DERIVED", record_id if record_id not in ("", ".") else f"{chrom}:{pos}:{ref}:{alt}",
                request_fingerprint, response_sha256, request_metadata, observed_at,
            )
        return None


def _fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def _parse_info(value):
    result = {}
    for item in value.split(";"):
        key, sep, val = item.partition("=")
        result[key] = val if sep else None
    return result


def _array_int(value, index):
    if value in (None, "", "."):
        return None
    parts = value.split(",")
    if index >= len(parts) or parts[index] in ("", "."):
        return None
    try:
        return int(parts[index])
    except ValueError:
        raise SecondaryPopulationProviderError("Population allele-count field is not an integer.") from None


def _scalar_int(value):
    if value in (None, "", "."):
        return None
    try:
        return int(value)
    except ValueError:
        raise SecondaryPopulationProviderError("Population allele-number field is not an integer.") from None


def _array_value(value, index):
    if value in (None, "", "."):
        return None
    parts = value.split(",")
    if index >= len(parts) or parts[index] in ("", "."):
        return None
    return parts[index]


def _parse_frequency(value):
    if value is None:
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise SecondaryPopulationProviderError("Population allele-frequency field is not numeric.") from None
    if not math.isfinite(result) or result < 0 or result > 1:
        raise SecondaryPopulationProviderError("Population allele-frequency field must be finite and between 0 and 1.")
    return result


def _validate_population_metrics(*, ac, an, af, af_text):
    if ac is not None and ac < 0:
        raise SecondaryPopulationProviderError("Population allele count cannot be negative.")
    if an is not None and an < 0:
        raise SecondaryPopulationProviderError("Population allele number cannot be negative.")
    if ac is not None and an is not None and ac > an:
        raise SecondaryPopulationProviderError("Population allele count cannot exceed allele number.")
    if an == 0:
        if ac not in (None, 0):
            raise SecondaryPopulationProviderError("Positive allele count is incompatible with zero allele number.")
        return None
    if an is None:
        # Keep count-only observations, but never expose AF without its denominator.
        return None
    if af is not None and ac is not None:
        expected = Decimal(ac) / Decimal(an)
        # Source AF values are commonly rounded in VCFs. Accept only differences
        # that fit the precision actually represented by the source field.
        source_af = Decimal(af_text)
        exponent = source_af.as_tuple().exponent
        rounding_tolerance = Decimal(5).scaleb(exponent - 1) if exponent < 0 else Decimal(0)
        if abs(source_af - expected) > rounding_tolerance:
            raise SecondaryPopulationProviderError(
                "Population allele frequency is inconsistent with AC/AN at the source precision."
            )
    if ac is not None:
        # Once the supplied AF is validated at its represented precision,
        # retain the exact count-derived value for downstream classification.
        return ac / an
    return af


def _contigs_match(resource_contig, variant_contig, policy):
    if policy == "EXACT":
        return resource_contig == variant_contig
    if policy == "CHR_PREFIX":
        def canonical(value):
            bare = value[3:] if value.lower().startswith("chr") else value
            return "M" if bare == "MT" else bare
        return canonical(resource_contig) == canonical(variant_contig)
    raise SecondaryPopulationProviderError(f"Unsupported contig policy {policy!r}.")
