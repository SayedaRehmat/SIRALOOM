from __future__ import annotations

import hashlib
import json
import math
import os
import signal
import subprocess
import time
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

from backend.app.domain.resource_source_contract import ResourceExecutionContract
from backend.app.domain.schemas import CanonicalVariant


class GnomADProviderError(RuntimeError):
    """Provider failure with explicit transient/permanent retry semantics."""

    def __init__(self, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.retryable = bool(retryable)


@dataclass(frozen=True)
class PopulationObservationData:
    population_level: str
    population_code: str
    population_label: str
    allele_count: int | None
    allele_number: int | None
    allele_frequency: float | None
    homozygote_count: int | None
    availability: str = "AVAILABLE"
    quality_status: str = "PASS"
    source_record_id: str | None = None
    request_fingerprint: str | None = None
    response_sha256: str | None = None
    request_metadata: dict[str, Any] | None = None
    observed_at: str | None = None


class GnomADGraphQLProvider:
    """Development/reference provider for targeted gnomAD ancestry lookups.

    gnomAD's public browser API is intended for targeted variant/gene/region use,
    not bulk VCF annotation. Therefore this provider is deliberately bounded and
    configurable. Production bulk annotation should use a validated local indexed
    resource where available.
    """

    provider_id = "gnomad-graphql"
    provider_version = "graphql"
    default_endpoint = "https://gnomad.broadinstitute.org/api"

    def __init__(self, endpoint: str | None = None, dataset_id: str = "gnomad_r4", delay_seconds: float = 0.0):
        self.endpoint = endpoint or self.default_endpoint
        self.dataset_id = dataset_id
        self.delay_seconds = max(0.0, delay_seconds)
        self.execution_scope = "UNSPECIFIED"

    @classmethod
    def from_execution_contract(
        cls,
        contract: ResourceExecutionContract,
        *,
        delay_seconds: float = 0.0,
    ) -> "GnomADGraphQLProvider":
        if contract.provider_id != "gnomAD":
            raise GnomADProviderError(
                f"Execution provider {contract.provider_id!r} does not match gnomAD."
            )
        if contract.provider_version != cls.provider_version:
            raise GnomADProviderError(
                f"Execution provider version {contract.provider_version!r} does not match gnomAD {cls.provider_version!r}."
            )
        if contract.access_method not in {"API", "HTTPS", "HTTP", "GRAPHQL"}:
            raise GnomADProviderError(
                f"gNOMAD requires an API/HTTP execution contract, got {contract.access_method!r}."
            )
        if not contract.endpoint:
            raise GnomADProviderError("gNOMAD execution contract does not contain an endpoint.")
        if not contract.dataset:
            raise GnomADProviderError("gNOMAD execution contract does not contain a dataset.")
        provider = cls(endpoint=contract.endpoint, dataset_id=contract.dataset, delay_seconds=delay_seconds)
        provider.execution_scope = contract.execution_scope
        return provider

    def query_variant(self, variant: CanonicalVariant) -> list[PopulationObservationData]:
        # gnomAD's GraphQL `variantId` uses its canonical hyphen-delimited
        # allele identifier (for example `1-11796321-G-A`). A colon-delimited
        # genomic coordinate is accepted by neither this field nor its
        # not-found semantics, and would otherwise persist a false NO_MATCH.
        variant_id = (
            f"{variant.chromosome.removeprefix('chr')}-{variant.position}-"
            f"{variant.reference}-{variant.alternate}"
        )
        query = """
        query Variant($variantId: String!, $dataset: DatasetId!) {
          variant(variantId: $variantId, dataset: $dataset) {
            joint {
              ac
              an
              homozygote_count
              populations { id ac an homozygote_count }
            }
            exome {
              ac
              an
              homozygote_count
              populations { id ac an homozygote_count }
            }
            genome {
              ac
              an
              homozygote_count
              populations { id ac an homozygote_count }
            }
          }
        }
        """
        variables = {"variantId": variant_id, "dataset": self.dataset_id}
        request_metadata = {
            "provider": self.provider_id,
            "provider_version": self.provider_version,
            "endpoint": self.endpoint,
            "dataset_selector": self.dataset_id,
            "variant_id": variant_id,
            "genome_build": variant.genome_build,
            "execution_scope": self.execution_scope,
        }
        request_fingerprint = hashlib.sha256(
            json.dumps(
                {"query": query, "variables": variables},
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        from datetime import datetime, timezone
        observed_at = datetime.now(timezone.utc).isoformat()
        try:
            with httpx.Client(timeout=30.0) as client:
                response = client.post(self.endpoint, json={"query": query, "variables": variables})
                response.raise_for_status()
                body = response.json()
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            retryable = status == 429 or 500 <= status <= 599
            raise GnomADProviderError(
                f"gnoMAD GraphQL request failed with HTTP {status}: {exc}",
                retryable=retryable,
            ) from exc
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise GnomADProviderError(
                f"gnoMAD GraphQL transport failure: {exc}",
                retryable=True,
            ) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise GnomADProviderError(
                f"gnoMAD GraphQL request failed: {exc}",
                retryable=False,
            ) from exc

        response_sha256 = hashlib.sha256(
            json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        if not isinstance(body, dict):
            raise GnomADProviderError("gnoMAD GraphQL response must be a JSON object")
        data = body.get("data")
        if not isinstance(data, dict) or "variant" not in data:
            raise GnomADProviderError("gnoMAD GraphQL response is missing data.variant")
        details = data["variant"]
        if details is not None and not isinstance(details, dict):
            raise GnomADProviderError("gnoMAD GraphQL data.variant must be an object or null")
        errors = body.get("errors") or []
        if not isinstance(errors, list):
            raise GnomADProviderError("gnoMAD GraphQL errors field must be a list")
        if errors:
            if any(not isinstance(item, dict) or not isinstance(item.get("message"), str) for item in errors):
                raise GnomADProviderError("gnoMAD GraphQL response contains malformed errors")
            messages = [item["message"] for item in errors]
            is_not_found = details is None and messages and all(
                message.strip().casefold() == "variant not found" for message in messages
            )
            if not is_not_found:
                raise GnomADProviderError(f"gnoMAD GraphQL errors: {errors}")
        if details is None:
            if self.delay_seconds:
                time.sleep(self.delay_seconds)
            return [
                PopulationObservationData(
                    population_level=level,
                    population_code=code,
                    population_label=label,
                    allele_count=None,
                    allele_number=None,
                    allele_frequency=None,
                    homozygote_count=None,
                    availability="NOT_FOUND",
                    quality_status="NO_MATCH",
                    request_fingerprint=request_fingerprint,
                    response_sha256=response_sha256,
                    request_metadata=request_metadata,
                    observed_at=observed_at,
                )
                for level, code, label in (
                    ("GLOBAL", "GLOBAL", "gnomAD joint"),
                    ("ANCESTRY", "MID", "Middle Eastern (joint)"),
                    ("GLOBAL", "GLOBAL_EXOMES", "gnomAD exomes"),
                    ("GLOBAL", "GLOBAL_GENOMES", "gnomAD genomes"),
                    ("ANCESTRY", "MID_EXOMES", "Middle Eastern (exomes)"),
                    ("ANCESTRY", "MID_GENOMES", "Middle Eastern (genomes)"),
                )
            ]

        observations: list[PopulationObservationData] = []
        source_record_id = variant_id
        joint_details = details.get("joint")
        if joint_details is None:
            joint_details = {"ac": None, "an": None, "homozygote_count": None}
        elif not isinstance(joint_details, dict):
            raise GnomADProviderError("gnoMAD GraphQL joint result must be an object or null")
        joint_ac, joint_an, joint_hom = _graphql_counts(
            joint_details, context="joint", nullable=True
        )
        joint_values_available = _frequency_available(joint_ac, joint_an)
        observations.append(
            PopulationObservationData(
                population_level="GLOBAL",
                population_code="GLOBAL",
                population_label="gnomAD joint",
                allele_count=joint_ac,
                allele_number=joint_an,
                allele_frequency=_af(joint_ac, joint_an),
                homozygote_count=joint_hom,
                availability="AVAILABLE" if joint_values_available else "NOT_AVAILABLE",
                quality_status="PASS" if joint_values_available else "NO_OBSERVATION",
                source_record_id=source_record_id,
                request_fingerprint=request_fingerprint,
                response_sha256=response_sha256,
                request_metadata=request_metadata,
                observed_at=observed_at,
            )
        )
        joint_populations = _graphql_populations(
            joint_details.get("populations"), context="joint"
        )
        mid_joint = joint_populations.get("mid")
        if mid_joint is not None:
            mid_ac, mid_an, mid_hom = mid_joint
        else:
            mid_ac = mid_an = mid_hom = None
        mid_joint_available = _frequency_available(mid_ac, mid_an)
        observations.append(
            PopulationObservationData(
                population_level="ANCESTRY",
                population_code="MID",
                population_label="Middle Eastern (joint)",
                allele_count=mid_ac,
                allele_number=mid_an,
                allele_frequency=_af(mid_ac, mid_an),
                homozygote_count=mid_hom,
                availability="AVAILABLE" if mid_joint_available else "NOT_AVAILABLE",
                quality_status="PASS" if mid_joint_available else "NO_ANCESTRY_OBSERVATION",
                source_record_id=source_record_id,
                request_fingerprint=request_fingerprint,
                response_sha256=response_sha256,
                request_metadata=request_metadata,
                observed_at=observed_at,
            )
        )
        for cohort in ("exome", "genome"):
            cohort_details = details.get(cohort)
            if cohort_details is None:
                cohort_details = {"ac": None, "an": None, "homozygote_count": None}
            elif not isinstance(cohort_details, dict):
                raise GnomADProviderError(f"gnoMAD GraphQL {cohort} result must be an object or null")
            cohort_code = f"{cohort.upper()}S"
            global_ac, global_an, global_hom = _graphql_counts(
                cohort_details, context=cohort, nullable=True
            )
            global_available = _frequency_available(global_ac, global_an)
            observations.append(
                PopulationObservationData(
                    population_level="GLOBAL",
                    population_code=f"GLOBAL_{cohort_code}",
                    population_label=f"gnomAD {cohort}s",
                    allele_count=global_ac,
                    allele_number=global_an,
                    allele_frequency=_af(global_ac, global_an),
                    homozygote_count=global_hom,
                    availability=("AVAILABLE" if global_available else "NOT_AVAILABLE"),
                    quality_status=("PASS" if global_available else "NO_OBSERVATION"),
                    source_record_id=source_record_id,
                    request_fingerprint=request_fingerprint,
                    response_sha256=response_sha256,
                    request_metadata=request_metadata,
                    observed_at=observed_at,
                )
            )
            populations = _graphql_populations(
                cohort_details.get("populations"), context=cohort
            )
            mid_pop = populations.get("mid")
            if mid_pop is not None:
                ac, an, hom = mid_pop
            else:
                ac = an = hom = None
            ancestry_available = _frequency_available(ac, an)
            observations.append(
                PopulationObservationData(
                    population_level="ANCESTRY",
                    population_code=f"MID_{cohort_code}",
                    population_label=f"Middle Eastern ({cohort}s)",
                    allele_count=ac,
                    allele_number=an,
                    allele_frequency=_af(ac, an),
                    homozygote_count=hom,
                    availability=("AVAILABLE" if ancestry_available else "NOT_AVAILABLE"),
                    quality_status=("PASS" if ancestry_available else "NO_ANCESTRY_OBSERVATION"),
                    source_record_id=source_record_id,
                    request_fingerprint=request_fingerprint,
                    response_sha256=response_sha256,
                    request_metadata=request_metadata,
                    observed_at=observed_at,
                )
            )
        if self.delay_seconds:
            time.sleep(self.delay_seconds)
        return observations


def _int_or_none(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _graphql_counts(
    values: dict[str, Any], *, context: str, nullable: bool
) -> tuple[int | None, int | None, int | None]:
    counts = tuple(
        _graphql_count(values, field=field, context=context, nullable=nullable)
        for field in ("ac", "an", "homozygote_count")
    )
    ac, an, _homozygotes = counts
    if ac is not None and an is not None and ac > an:
        raise GnomADProviderError(
            f"gnoMAD GraphQL {context} allele count exceeds allele number"
        )
    return counts


def _graphql_count(
    values: dict[str, Any], *, field: str, context: str, nullable: bool
) -> int | None:
    if field not in values:
        raise GnomADProviderError(
            f"gnoMAD GraphQL {context} result is missing {field}"
        )
    value = values[field]
    if value is None and nullable:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise GnomADProviderError(
            f"gnoMAD GraphQL {context}.{field} must be a non-negative integer"
        )
    return value


def _graphql_populations(
    populations: Any, *, context: str
) -> dict[str, tuple[int | None, int | None, int | None]]:
    if populations is None:
        return {}
    if not isinstance(populations, list):
        raise GnomADProviderError(
            f"gnoMAD GraphQL {context}.populations must be a list"
        )
    result: dict[str, tuple[int | None, int | None, int | None]] = {}
    for population in populations:
        if not isinstance(population, dict):
            raise GnomADProviderError(
                f"gnoMAD GraphQL {context}.populations must contain objects"
            )
        population_id = population.get("id")
        # SIRALOOM currently consumes the aggregate Middle Eastern cohort only.
        # gnomAD's live API also returns unlabeled aggregate and sex-stratified
        # rows (including empty IDs and repeated XX/XY IDs); those rows are not
        # ancestry evidence and must not invalidate the usable `mid` record.
        if not isinstance(population_id, str) or not population_id.strip():
            continue
        key = population_id.casefold()
        if key != "mid":
            continue
        if key in result:
            raise GnomADProviderError(
                f"gnoMAD GraphQL {context} contains duplicate population id {population_id!r}"
            )
        counts = _graphql_counts(
            population, context=f"{context}.population[{population_id}]", nullable=True
        )
        result[key] = counts
    return result


def _frequency_available(ac: int | None, an: int | None) -> bool:
    """A frequency is interpretable only when a positive allele number exists."""
    return ac is not None and ac >= 0 and an is not None and an > 0 and ac <= an


def _af(ac: int | None, an: int | None) -> float | None:
    if not _frequency_available(ac, an):
        return None
    return ac / an


class LocalGnomADTabixProvider:
    """Query a bgzip+tabix indexed gnomAD VCF by exact locus.

    Designed for on-premise laboratory deployment. It uses the tabix executable
    rather than loading a multi-hundred-GB release into Python memory.
    """

    provider_id = "gnomad-local-tabix"
    provider_version = "vcf-tabix"

    # gnomAD v4.1 joint (exome+genome) release fields use a ``_joint`` suffix
    # (``AC_joint``, ``AC_joint_mid``, ``AF_grpmax_joint``...). The original
    # per-dataset releases use no suffix.
    SUPPORTED_FIELD_SUFFIXES = frozenset({"", "_joint"})

    def __init__(self, vcf_path: str, field_suffix: str = "", allele_number_sites_path: str | None = None,
                 chromosome_files: dict[str, str] | None = None):
        if field_suffix not in self.SUPPORTED_FIELD_SUFFIXES:
            raise GnomADProviderError(f"Unsupported gnomAD field suffix {field_suffix!r}")
        self.vcf_path = vcf_path
        self.field_suffix = field_suffix
        # gnomAD v4.1 publishes the allele number at every called site
        # (allele_number_all_sites.tsv.bgz), so that a variant absent from the release can be
        # told apart from a site gnomAD did not call. Converted to a tabix-indexed
        # chrom/pos/AN table for the same dataset as ``vcf_path``.
        self.allele_number_sites_path = allele_number_sites_path
        self.execution_scope = "UNSPECIFIED"
        # gnomAD publishes one file for each chromosome; a laboratory need not join them (about 170 GB for the exomes).
        self.chromosome_files = dict(chromosome_files or {})
        self._windows: dict[tuple[str, int], bool] = {}

    WINDOW = 1_000_000

    def _file_of(self, chromosome: str) -> str:
        return self.chromosome_files.get(chromosome, self.vcf_path)

    def _frequency_records(self, regions: list[tuple[str, int]], timeout: int) -> str:
        """The records at these (chromosome, position) places, each file read once."""
        import tempfile

        by_file: dict[str, list[tuple[str, int]]] = {}
        for chromosome, position in regions:
            by_file.setdefault(self._file_of(chromosome), []).append((chromosome, position))
        out = []
        for path, places in by_file.items():
            with tempfile.NamedTemporaryFile("w", suffix=".regions", delete=False) as handle:
                handle.writelines(f"{c}\t{p}\t{p}\n" for c, p in places)
            try:
                out.append(self._tabix(["-R", handle.name], timeout=timeout, path=path))
            finally:
                os.unlink(handle.name)
        return "".join(out)

    def _file_reaches(self, chromosome: str, position: int) -> bool:
        """The frequency file has at least one variant in this megabase.

        The table of called sites may cover more than the frequency file (one chromosome's file, a partial copy). There every
        variant would look absent from gnomAD and get PM2. A megabase in which gnomAD called sites always holds variants.
        """
        key = (chromosome, position // self.WINDOW)
        if key not in self._windows:
            start = key[1] * self.WINDOW + 1
            try:
                proc = subprocess.Popen(["tabix", self._file_of(chromosome), f"{chromosome}:{start}-{start + self.WINDOW - 1}"],
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
            except FileNotFoundError as exc:
                raise GnomADProviderError("tabix executable is not available") from exc
            with proc:
                self._windows[key] = bool(proc.stdout.read(1))
                proc.kill()  # one record is enough
        return self._windows[key]

    def _field(self, base: str, group: str | None = None) -> str:
        """Return the INFO key for ``base`` (AC/AN/AF/nhomalt) and an optional ancestry group."""
        return f"{base}{self.field_suffix}{'_' + group if group else ''}"

    @classmethod
    def from_execution_contract(cls, contract: ResourceExecutionContract) -> "LocalGnomADTabixProvider":
        if contract.provider_id != cls.provider_id:
            raise GnomADProviderError(
                f"Execution provider {contract.provider_id!r} does not match local gnomAD."
            )
        if contract.provider_version != cls.provider_version:
            raise GnomADProviderError(
                f"Execution provider version {contract.provider_version!r} does not match local gnomAD {cls.provider_version!r}."
            )
        if contract.access_method not in {"LOCAL", "FILE", "LOCAL_ONLY"}:
            raise GnomADProviderError(
                f"Local gnomAD requires a LOCAL/FILE execution contract, got {contract.access_method!r}."
            )
        if not contract.location:
            raise GnomADProviderError("Local gnomAD execution contract does not contain a location.")
        toolchain = dict(getattr(contract, "toolchain", None) or {})
        if toolchain.get("allele_number_sites"):
            # Absence is only meaningful against the complete release of the same dataset:
            # a laboratory subset of the VCF would make every variant outside it look absent.
            if str(toolchain.get("allele_number_sites_dataset") or "") != str(contract.dataset or ""):
                raise GnomADProviderError(
                    "gnomAD allele-number sites table must declare the same dataset as the frequency VCF."
                )
            # COMPLETE_WITHIN_ALLELE_NUMBER_REGIONS: a regional extract that keeps every record of
            # the release inside the regions the allele-number table covers (the table is cut to the
            # same regions, so a position outside them has no row and is reported as not called).
            if str(toolchain.get("frequency_vcf_scope") or "") not in {
                "COMPLETE_RELEASE", "COMPLETE_WITHIN_ALLELE_NUMBER_REGIONS",
            }:
                raise GnomADProviderError(
                    "gnomAD allele-number sites require frequency_vcf_scope=COMPLETE_RELEASE "
                    "(the frequency VCF must hold every variant of the release in the covered regions)."
                )
        provider = cls(
            contract.location,
            field_suffix=str(toolchain.get("field_suffix") or ""),
            allele_number_sites_path=str(toolchain.get("allele_number_sites") or "") or None,
            chromosome_files=toolchain.get("chromosome_files"),
        )
        provider.execution_scope = contract.execution_scope
        return provider

    def _tabix(self, args: list[str], timeout: int, path: str | None = None) -> str:
        try:
            proc = subprocess.Popen(
                ["tabix", path or self.vcf_path, *args],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                start_new_session=True,
            )
            try:
                stdout, stderr = proc.communicate(timeout=timeout)
            except subprocess.TimeoutExpired as exc:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
                raise GnomADProviderError("tabix timed out and its process group was terminated") from exc
        except FileNotFoundError as exc:
            raise GnomADProviderError("tabix executable is not available") from exc
        from backend.app.adapters.tabix_result import why_it_failed

        if failure := why_it_failed(proc.returncode, stderr):
            raise GnomADProviderError(f"The gnomAD file could not be read: {failure}")
        return stdout

    def query_variant(self, variant: CanonicalVariant) -> list[PopulationObservationData]:
        region = f"{variant.chromosome}:{variant.position}-{variant.position}"
        site_an = None
        if self.allele_number_sites_path:
            site_an = self._site_allele_numbers(self._tabix([region], timeout=30, path=self.allele_number_sites_path))
        return self._observations_or_set_aside(
            variant, region, self._tabix([region], timeout=30, path=self._file_of(variant.chromosome)), site_an)

    def _observations_or_set_aside(self, variant, region, stdout, site_an=None) -> list[PopulationObservationData]:
        """Observations for one variant; a source record SIRALOOM cannot read is set aside, not fatal.

        One unreadable gnomAD record (a new INFO layout, a damaged value) used to stop the population step of a
        whole genome. The variant now gets one GLOBAL observation with availability SOURCE_ERROR and the reason;
        frequency criteria treat it as missing data (review, never "absent"), and the workflow counts these and
        refuses the step when more than a small fraction of variants are affected (a damaged release).
        """
        try:
            return self._observations(variant, region, stdout, site_an)
        except GnomADProviderError as exc:
            return [PopulationObservationData(
                population_level="GLOBAL", population_code="GLOBAL", population_label="Global",
                allele_count=None, allele_number=None, allele_frequency=None, homozygote_count=None,
                availability="SOURCE_ERROR", quality_status="SOURCE_RECORD_UNREADABLE",
                source_record_id=None,
                request_metadata={"provider": self.provider_id, "resource_location": self.vcf_path,
                                  "region": region, "error": str(exc)[:500]},
            )]

    @staticmethod
    def _site_allele_numbers(stdout: str) -> dict[tuple[str, int], str]:
        rows: dict[tuple[str, int], str] = {}
        for line in stdout.splitlines():
            fields = line.split("\t")
            if len(fields) < 3:
                raise GnomADProviderError("gnomAD allele-number table returned a malformed row")
            try:
                rows[(fields[0], int(fields[1]))] = line
            except ValueError as exc:
                raise GnomADProviderError("gnomAD allele-number table returned a non-integer position") from exc
        return rows

    def query_variants(self, variants: list[CanonicalVariant]) -> list[list[PopulationObservationData]]:
        """Query many variants with one tabix pass (``tabix -R``), as labs annotate a whole VCF.

        Starting one tabix process per variant costs a process start and an index load each
        time; on an exome-scale case (~100k variants) that dominated the population step.
        The batched read returns, for each variant, exactly the records that the single-region
        query ``chrom:pos-pos`` returns (records whose span overlaps the position, in file
        order), so fingerprints and observations are identical to ``query_variant``.
        """
        if not variants:
            return []
        import tempfile

        positions = sorted({(v.chromosome, v.position) for v in variants})
        with tempfile.NamedTemporaryFile("w", suffix=".regions", delete=False) as fh:
            for chrom, pos in positions:
                fh.write(f"{chrom}\t{pos}\t{pos}\n")
            regions_path = fh.name
        try:
            stdout = self._frequency_records(positions, timeout=max(60, 30 + len(positions) // 20))
            site_an = None
            if self.allele_number_sites_path:
                site_an = self._site_allele_numbers(self._tabix(
                    ["-R", regions_path], timeout=max(60, 30 + len(positions) // 20),
                    path=self.allele_number_sites_path))
        finally:
            os.unlink(regions_path)
        # tabix -R does not merge regions: a record overlapping several requested positions is
        # printed once per region. Keep each record once, at its first (file-order) occurrence.
        seen: set[str] = set()
        records: list[tuple[str, int, int, str]] = []
        for line in stdout.splitlines():
            if not line or line in seen:
                continue
            seen.add(line)
            fields = line.split("\t")
            if len(fields) < 8:
                raise GnomADProviderError(
                    "Local gnomAD tabix returned a malformed VCF record with fewer than 8 fixed fields"
                )
            try:
                begin = int(fields[1])
            except ValueError as exc:
                raise GnomADProviderError(
                    "Local gnomAD tabix returned a VCF record with a non-integer POS"
                ) from exc
            records.append((fields[0], begin, _record_end(begin, fields[3], fields[7]), line))
        by_chrom: dict[str, list[tuple[int, int, str]]] = {}
        for chrom, begin, end, line in records:
            by_chrom.setdefault(chrom, []).append((begin, end, line))
        results = []
        for variant in variants:
            region = f"{variant.chromosome}:{variant.position}-{variant.position}"
            lines = [line for begin, end, line in by_chrom.get(variant.chromosome, ())
                     if begin <= variant.position <= end]
            results.append(self._observations_or_set_aside(variant, region, "".join(f"{x}\n" for x in lines), site_an))
        return results

    def _observations(
        self, variant: CanonicalVariant, region: str, stdout: str,
        site_an: dict[tuple[str, int], str] | None = None,
    ) -> list[PopulationObservationData]:
        from datetime import datetime, timezone

        request_metadata = {
            "provider": self.provider_id,
            "provider_version": self.provider_version,
            "resource_location": self.vcf_path,
            "region": region,
            "genome_build": variant.genome_build,
            "execution_scope": self.execution_scope,
        }
        request_fingerprint = hashlib.sha256(
            json.dumps(
                {
                    **request_metadata,
                    "reference": variant.reference,
                    "alternate": variant.alternate,
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        site_an_line = None
        if site_an is not None:
            request_metadata["allele_number_sites_location"] = self.allele_number_sites_path
            site_an_line = site_an.get((variant.chromosome, variant.position))
            response_sha256 = hashlib.sha256(
                (stdout + "#allele_number_site\n" + (site_an_line or "") + "\n").encode("utf-8")
            ).hexdigest()
        else:
            response_sha256 = hashlib.sha256(stdout.encode("utf-8")).hexdigest()
        observed_at = datetime.now(timezone.utc).isoformat()

        best: dict[str, Any] | None = None
        for line in stdout.splitlines():
            fields = line.split("\t")
            if len(fields) < 8:
                raise GnomADProviderError(
                    "Local gnomAD tabix returned a malformed VCF record with fewer than 8 fixed fields"
                )
            record_chrom, pos_s, _vid, ref, alt, _qual, _flt, info_s = fields[:8]
            try:
                record_position = int(pos_s)
            except ValueError as exc:
                raise GnomADProviderError(
                    "Local gnomAD tabix returned a VCF record with a non-integer POS"
                ) from exc
            if record_position < 0:
                raise GnomADProviderError(
                    "Local gnomAD tabix returned a VCF record with a negative POS"
                )
            if record_chrom.removeprefix("chr") != variant.chromosome.removeprefix("chr"):
                continue
            if record_position != variant.position or ref.upper() != variant.reference.upper():
                continue
            alts = alt.split(",")
            if variant.alternate.upper() not in [a.upper() for a in alts]:
                continue
            alt_index = [a.upper() for a in alts].index(variant.alternate.upper())
            info = _parse_info(info_s)
            if best is not None:
                raise GnomADProviderError(
                    "Local gnomAD tabix returned multiple records matching the same normalized allele"
                )
            best = {"info": info, "alt_index": alt_index, "variant_id": f"{record_chrom}:{pos_s}:{ref}:{alt}",
                    "filter": (_flt or ".").strip()}

        if best is None and site_an is not None:
            return self._absent_observations(
                variant, site_an_line, request_fingerprint=request_fingerprint,
                response_sha256=response_sha256, request_metadata=request_metadata, observed_at=observed_at,
            )
        if best is None:
            return [
                PopulationObservationData(
                    population_level=level,
                    population_code=code,
                    population_label=label,
                    allele_count=None,
                    allele_number=None,
                    allele_frequency=None,
                    homozygote_count=None,
                    availability="NOT_FOUND",
                    quality_status="NO_MATCH",
                    request_fingerprint=request_fingerprint,
                    response_sha256=response_sha256,
                    request_metadata=request_metadata,
                    observed_at=observed_at,
                )
                for level, code, label in (
                    ("GLOBAL", "GLOBAL", "Global"),
                    ("ANCESTRY", "MID", "Middle Eastern"),
                )
            ]

        observations: list[PopulationObservationData] = []
        info = best["info"]
        for code, label in (("GLOBAL", "Global"), ("MID", "Middle Eastern")):
            group = None if code == "GLOBAL" else "mid"
            suffix = "" if group is None else "_mid"
            ac = _array_count(
                info.get(self._field("AC", group)),
                best["alt_index"],
                field=f"AC{suffix}",
            )
            an = _nonnegative_count(info.get(self._field("AN", group)), field=f"AN{suffix}")
            af_text = _array_text(info.get(self._field("AF", group)), best["alt_index"])
            hom = _array_count(
                info.get(self._field("nhomalt", group)),
                best["alt_index"],
                field=f"nhomalt{suffix}",
            )
            if ac is not None and an is not None and ac > an:
                raise GnomADProviderError(
                    f"Local gnomAD {suffix or 'global'} allele count exceeds allele number"
                )
            # A source AF is not interpretable without a callable denominator.
            # Never expose it as a frequency when AN is missing or zero.
            if not _frequency_available(ac, an):
                af = None
            else:
                if af_text is not None:
                    _validate_source_af_matches_counts(
                        af_text, ac=ac, an=an, context=suffix or "global"
                    )
                # AC/AN is the exact frequency represented by these same
                # gnomAD VCF fields. Store that value rather than a rounded AF.
                af = _af(ac, an)
            availability = "AVAILABLE" if _frequency_available(ac, an) else "NOT_AVAILABLE"
            observations.append(
                PopulationObservationData(
                    population_level="GLOBAL" if code == "GLOBAL" else "ANCESTRY",
                    population_code=code,
                    population_label=label,
                    allele_count=ac,
                    allele_number=an,
                    allele_frequency=af,
                    homozygote_count=hom,
                    availability=availability,
                    source_record_id=best["variant_id"],
                    request_fingerprint=request_fingerprint,
                    response_sha256=response_sha256,
                    request_metadata=request_metadata,
                    observed_at=observed_at,
                )
            )
        observations.extend(self._summary_observations(
            info, best, request_fingerprint=request_fingerprint,
            response_sha256=response_sha256, request_metadata=request_metadata,
            observed_at=observed_at,
        ))
        total = next((o for o in observations if o.population_level == "GLOBAL"), None)
        if (best["filter"] not in {"PASS", "."} and total is not None and total.allele_count == 0
                and (total.allele_number or 0) > 0):
            # Listed, but no person in gnomAD has a confident genotype with it (gnomAD filter AC0): the same
            # knowledge as a variant that is not listed at a called site, so it counts as absent.
            from dataclasses import replace
            return [replace(obs, quality_status=f"NO_CONFIDENT_CARRIER:{best['filter']}") for obs in observations]
        if best["filter"] not in {"PASS", "."}:
            # gnomAD marks sites that failed its own QC (e.g. AC0, AS_VQSR,
            # InbreedingCoeff) in FILTER. Their frequencies are kept for the
            # reviewer but must not support or refute a frequency criterion.
            from dataclasses import replace
            observations = [
                replace(obs, availability="SOURCE_QC_FAILED", quality_status=f"SOURCE_FILTERED:{best['filter']}")
                for obs in observations
            ]
        return observations


    def _absent_observations(self, variant, site_an_line, **provenance) -> list[PopulationObservationData]:
        """The variant is not in the release: report gnomAD's allele number at the site, if called.

        An allele absent at a site gnomAD called in N alleles is AC=0 of AN=N (AF 0, with a known
        denominator), which frequency criteria can evaluate against their minimum allele number.
        A site with no row was not called in gnomAD at all: absence there is not evidence of rarity.
        """
        mid = PopulationObservationData(
            population_level="ANCESTRY", population_code="MID", population_label="Middle Eastern",
            allele_count=None, allele_number=None, allele_frequency=None, homozygote_count=None,
            availability="NOT_FOUND", quality_status="NO_MATCH", **provenance,
        )
        if site_an_line is not None and not self._file_reaches(variant.chromosome, variant.position):
            return [PopulationObservationData(
                population_level="GLOBAL", population_code="GLOBAL", population_label="Global",
                allele_count=None, allele_number=None, allele_frequency=None, homozygote_count=None,
                availability="NOT_COVERED", quality_status="FREQUENCY_FILE_DOES_NOT_REACH_HERE", **provenance,
            ), mid]
        if site_an_line is None:
            return [PopulationObservationData(
                population_level="GLOBAL", population_code="GLOBAL", population_label="Global",
                allele_count=None, allele_number=None, allele_frequency=None, homozygote_count=None,
                availability="NOT_COVERED", quality_status="SITE_NOT_CALLED_IN_SOURCE", **provenance,
            ), mid]
        an = _nonnegative_count(site_an_line.split("\t")[2].strip() or None, field="AN (all sites)")
        called = an is not None and an > 0
        return [PopulationObservationData(
            population_level="GLOBAL", population_code="GLOBAL", population_label="Global",
            allele_count=0 if called else None, allele_number=an,
            allele_frequency=0.0 if called else None, homozygote_count=0 if called else None,
            availability="AVAILABLE" if called else "NOT_COVERED",
            quality_status="ABSENT_AT_CALLED_SITE" if called else "SITE_NOT_CALLED_IN_SOURCE",
            source_record_id=f"allele_number_all_sites:{variant.chromosome}:{variant.position}",
            **provenance,
        ), mid]

    def _summary_observations(self, info, best, **provenance) -> list[PopulationObservationData]:
        """gnomAD's own grpmax and filtering-allele-frequency summaries, when published.

        ClinGen SVI frequency criteria (BA1/BS1; Ghosh et al. 2018, Whiffin et al. 2017)
        are defined on the filtering allele frequency (FAF95, the lower bound of the
        95% Poisson CI) of the continental group with the highest value. gnomAD
        publishes that value; SIRALOOM reports it verbatim and never recomputes it.
        Summaries are emitted only when the source release carries the fields.
        """
        out: list[PopulationObservationData] = []
        index = best["alt_index"]
        sfx = self.field_suffix
        grp_key = f"AF_grpmax{sfx}"
        if grp_key in info:
            ac = _array_count(info.get(f"AC_grpmax{sfx}"), index, field="AC_grpmax")
            an = _array_count(info.get(f"AN_grpmax{sfx}"), index, field="AN_grpmax")
            group = _array_text(info.get(f"grpmax{sfx}"), index)
            hom = _array_count(info.get(f"nhomalt_grpmax{sfx}"), index, field="nhomalt_grpmax") if f"nhomalt_grpmax{sfx}" in info else None
            available = _frequency_available(ac, an)
            out.append(PopulationObservationData(
                population_level="GROUP_MAXIMUM", population_code="GRPMAX",
                population_label=f"Group maximum ({group})" if group else "Group maximum",
                allele_count=ac, allele_number=an, allele_frequency=_af(ac, an) if available else None,
                homozygote_count=hom, availability="AVAILABLE" if available else "NOT_AVAILABLE",
                source_record_id=best["variant_id"], **provenance,
            ))
        faf_key = f"fafmax_faf95_max{sfx}"
        if faf_key in info:
            faf = _array_float(info.get(faf_key), index)
            group = _array_text(info.get(f"fafmax_faf95_max_gen_anc{sfx}"), index)
            an = _nonnegative_count(info.get(self._field("AN", group)), field="AN_faf_group") if group else None
            available = faf is not None and an is not None and an > 0
            out.append(PopulationObservationData(
                population_level="FILTERING_AF", population_code="FAF95_MAX",
                population_label=f"FAF95 maximum ({group})" if group else "FAF95 maximum",
                allele_count=None, allele_number=an, allele_frequency=faf if available else None,
                homozygote_count=None, availability="AVAILABLE" if available else "NOT_AVAILABLE",
                source_record_id=best["variant_id"], **provenance,
            ))
        return out


def _record_end(begin: int, ref: str, info: str) -> int:
    """Last reference position of a VCF record, as htslib's tabix computes it (INFO END, else REF length)."""
    for item in info.split(";"):
        if item.startswith("END="):
            try:
                return max(begin, int(item[4:]))
            except ValueError:
                break
    return begin + max(len(ref), 1) - 1


def _parse_info(info: str) -> dict[str, str | None]:
    result: dict[str, str | None] = {}
    for item in info.split(";"):
        if "=" not in item:
            result[item] = None
            continue
        key, value = item.split("=", 1)
        result[key] = value
    return result


def _array_value(value: str | None, index: int) -> int | None:
    if value is None:
        return None
    parts = value.split(",")
    if index >= len(parts) or parts[index] in {"", "."}:
        return None
    return _int_or_none(parts[index])


def _array_text(value: str | None, index: int) -> str | None:
    if value is None:
        return None
    parts = value.split(",")
    if index >= len(parts):
        raise GnomADProviderError("Local gnomAD AF has no value for the requested alternate allele")
    raw_value = parts[index]
    return None if raw_value in {"", "."} else raw_value


def _validate_source_af_matches_counts(
    af_text: str, *, ac: int | None, an: int | None, context: str
) -> None:
    if ac is None or an is None or an <= 0:
        return
    try:
        reported = Decimal(af_text)
    except InvalidOperation as exc:
        raise GnomADProviderError("Local gnomAD AF is not a valid decimal") from exc
    if not reported.is_finite() or reported < 0 or reported > 1:
        raise GnomADProviderError("Local gnomAD AF must be a finite frequency between 0 and 1")
    expected = Decimal(ac) / Decimal(an)
    exponent = reported.as_tuple().exponent
    rounding_tolerance = Decimal(5).scaleb(exponent - 1) if exponent < 0 else Decimal(0)
    # A file written with all digits of a computer number differs in the last one; that is no inconsistency.
    if abs(reported - expected) > max(rounding_tolerance, expected * Decimal("1e-12")):
        raise GnomADProviderError(
            f"Local gnomAD {context} AF is inconsistent with AC/AN at the source precision"
        )


def _nonnegative_count(value: str | None, *, field: str) -> int | None:
    if value in (None, "", "."):
        return None
    digits = value.removeprefix("+")
    if not digits or not digits.isascii() or not digits.isdigit():
        raise GnomADProviderError(
            f"Local gnomAD {field} must be a non-negative integer or missing"
        )
    return int(digits)


def _array_count(value: str | None, index: int, *, field: str) -> int | None:
    if value in (None, "", "."):
        return None
    parts = value.split(",")
    if index >= len(parts):
        raise GnomADProviderError(
            f"Local gnomAD {field} has no value for the requested alternate allele"
        )
    return _nonnegative_count(parts[index], field=field)


def _array_float(value: str | None, index: int) -> float | None:
    raw_value = _array_text(value, index)
    if raw_value is None:
        return None
    try:
        parsed = float(raw_value)
    except ValueError as exc:
        raise GnomADProviderError("Local gnomAD AF must be a finite frequency") from exc
    if not math.isfinite(parsed) or not 0 <= parsed <= 1:
        raise GnomADProviderError("Local gnomAD AF must be between zero and one")
    return parsed
