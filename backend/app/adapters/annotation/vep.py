from __future__ import annotations

import hashlib
import json
import logging
import os
import random
import re
import signal
import stat
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

from backend.app.domain.provider_contract import (
    ProviderEvidenceResult,
    ProviderNormalizedResult,
    ProviderRawResult,
    ProviderRequest,
    ScientificResourceProvider,
)
from backend.app.domain.resource_capabilities import ResourceCapability
from backend.app.domain.resource_source_contract import ResourceExecutionContract
from backend.app.domain.schemas import CanonicalVariant
from backend.app.domain.tool_execution import (
    InputArtifact,
    OutputArtifact,
    ScientificResourceBinding,
    ToolExecutionRequest,
    ToolIdentity,
    current_platform_id,
)

logger = logging.getLogger(__name__)


# Bounded quarantine: at most this share of a batch (and never fewer than QUARANTINE_MIN_RECORDS) may be declined
# by VEP with a stated reason before the batch is treated as a systematic failure.
QUARANTINE_MAX_FRACTION = 0.001
QUARANTINE_MIN_RECORDS = 5


def _vep_fork_count() -> int:
    import os

    from backend.app.config import settings

    configured = int(getattr(settings, "vep_fork", 0) or 0)
    available = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 1)
    # Share the machine with the other analyses this worker runs at the same time.
    concurrent = max(1, int(getattr(settings, "celery_concurrency", 1) or 1))
    return max(1, min(configured or available // concurrent, 8))


def _run_timeout_seconds(variant_count: int) -> int:
    """Wall-clock limit for one VEP run: start-up allowance plus a per-variant budget."""
    return 300 + max(0, int(variant_count)) // 2


class VEPProviderError(RuntimeError):
    def __init__(self, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable



# Governed VEP plugins (Ensembl VEP_plugins repository). Each laboratory supplies
# the plugin module and the score files under its own licence (SpliceAI scores are
# Illumina-licensed; CADD is free for non-commercial use only). SIRALOOM pins every
# file by SHA-256 and passes the exact documented plugin arguments.
VEP_PLUGIN_SPECS: dict[str, dict[str, Any]] = {
    "SpliceAI": {"files": ("snv", "indel"), "output_fields": ("spliceai_pred_ds_ag", "spliceai_pred_ds_al",
                 "spliceai_pred_ds_dg", "spliceai_pred_ds_dl", "spliceai_pred_dp_ag", "spliceai_pred_dp_al",
                 "spliceai_pred_dp_dg", "spliceai_pred_dp_dl", "spliceai_pred_symbol")},
    "REVEL": {"files": ("file",), "output_fields": ("revel",)},
    "AlphaMissense": {"files": ("file",), "output_fields": ("am_pathogenicity", "am_class")},
    "CADD": {"files": ("snv", "indels"), "output_fields": ("cadd_phred", "cadd_raw")},
    # NMD (Ensembl, Apache-2.0, no data file): flags stop_gained/frameshift/splice variants that escape
    # nonsense-mediated decay; an absent flag on such a variant means NMD is predicted.
    "NMD": {"files": (), "output_fields": ("nmd",)},
}


# Plugins whose score files are licensed for commercial/clinical use: SpliceAI (Illumina, CC BY-NC 4.0
# without a commercial licence) and CADD (free for non-commercial use; commercial licence via UW
# CoMotion). The laboratory records its own licence before SIRALOOM will run them.
LICENSED_PLUGINS = frozenset({"SpliceAI", "CADD"})


NESTED_PLUGIN_OUTPUT = {"alphamissense": "", "spliceai": "spliceai_pred_", "cadd": "cadd_"}


def parse_vep_plugins(toolchain: dict) -> tuple[str | None, list[dict[str, Any]]]:
    """Validate the governed plugin declarations of a VEP execution contract."""
    declared = toolchain.get("plugins") or []
    if not declared:
        return None, []
    if not isinstance(declared, list):
        raise VEPProviderError("VEP plugins must be a list of governed plugin declarations.")
    dir_plugins = str(toolchain.get("dir_plugins") or "").strip()
    if not dir_plugins or not Path(dir_plugins).is_absolute():
        raise VEPProviderError("VEP plugins require an absolute dir_plugins path.")
    plugins: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in declared:
        name = str((item or {}).get("name") or "")
        spec = VEP_PLUGIN_SPECS.get(name)
        if spec is None:
            raise VEPProviderError(f"Unsupported VEP plugin {name!r}; supported: {', '.join(sorted(VEP_PLUGIN_SPECS))}.")
        if name in seen:
            raise VEPProviderError(f"VEP plugin {name} declared twice.")
        seen.add(name)
        module_sha256 = str(item.get("module_sha256") or "").lower()
        if not re.fullmatch(r"[0-9a-f]{64}", module_sha256):
            raise VEPProviderError(f"VEP plugin {name} must pin module_sha256 ({name}.pm).")
        files = dict(item.get("files") or {})
        digests = {k: str(v).lower() for k, v in dict(item.get("files_sha256") or {}).items()}
        for key in spec["files"]:
            path = str(files.get(key) or "")
            if not path or not Path(path).is_absolute():
                raise VEPProviderError(f"VEP plugin {name} must declare an absolute '{key}' file.")
            if "," in path or "=" in path:
                raise VEPProviderError(f"VEP plugin {name} file path may not contain ',' or '='.")
            if not re.fullmatch(r"[0-9a-f]{64}", digests.get(key, "")):
                raise VEPProviderError(f"VEP plugin {name} must pin files_sha256['{key}'].")
        unexpected = set(files) - set(spec["files"])
        if unexpected:
            raise VEPProviderError(f"VEP plugin {name} has unsupported file keys: {', '.join(sorted(unexpected))}.")
        licence = dict(item.get("licence") or {})
        if name in LICENSED_PLUGINS and (
            str(licence.get("status") or "").upper() != "VERIFIED" or not str(licence.get("reference") or "").strip()
        ):
            raise VEPProviderError(
                f"VEP plugin {name} uses licensed score files: record the laboratory's license "
                "(licence.status VERIFIED and licence.reference) before it can run."
            )
        plugins.append({"name": name, "module_sha256": module_sha256,
                        **({"licence": {"status": "VERIFIED", "reference": str(licence["reference"]).strip()}}
                           if name in LICENSED_PLUGINS else {}),
                        "files": {k: str(files[k]) for k in spec["files"]},
                        "files_sha256": {k: digests[k] for k in spec["files"]},
                        "version": str(item.get("version") or "")})
    return dir_plugins, plugins


def vep_plugin_arguments(dir_plugins: str | None, plugins: list[dict[str, Any]]) -> list[str]:
    if not plugins:
        return []
    args = ["--dir_plugins", str(dir_plugins)]
    for plugin in plugins:
        params = ",".join(f"{key}={plugin['files'][key]}" for key in VEP_PLUGIN_SPECS[plugin["name"]]["files"])
        args += ["--plugin", f"{plugin['name']},{params}" if params else plugin["name"]]
    return args


def _intergenic(record: dict[str, Any]) -> dict[str, Any]:
    """Between genes VEP writes the scores that need no gene (CADD) under intergenic_consequences."""
    items = record.get("intergenic_consequences")
    return items[0] if isinstance(items, list) and items and isinstance(items[0], dict) else {}


def plugin_predictions(transcript: dict[str, Any], plugins: list[dict[str, Any]]) -> dict[str, Any]:
    """Plugin scores from the selected transcript, keyed by plugin; VEP JSON keys are matched case-insensitively."""
    lowered = {str(k).lower(): v for k, v in (transcript or {}).items()}
    # VEP's JSON output nests some plugin results under the plugin's name, e.g.
    # "alphamissense": {"am_class": ..., "am_pathogenicity": ...} and
    # "spliceai": {"DS_AG": ..., "DP_AG": ..., "SYMBOL": ...}; tab/VCF output uses flat names
    # ("am_pathogenicity", "SpliceAI_pred_DS_AG"). Both forms are read.
    for name, prefix in NESTED_PLUGIN_OUTPUT.items():
        nested = lowered.get(name)
        if isinstance(nested, dict):
            for key, value in nested.items():
                lowered.setdefault(f"{prefix}{str(key).lower()}", value)
    out: dict[str, Any] = {}
    for plugin in plugins:
        values = {f: lowered[f] for f in VEP_PLUGIN_SPECS[plugin["name"]]["output_fields"] if f in lowered}
        out[plugin["name"]] = values or None
    return out


def _sha256_path(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

class VEPProvider(ScientificResourceProvider):
    """Laboratory VEP execution provider.

    The execution contract supplies the qualified VEP binary/cache location.
    SIRALOOM never downloads a cache or silently substitutes a VEP version.

    VEP is run in local/offline cache mode for laboratory execution. Ensembl
    documents --offline + --cache as the appropriate no-network mode and
    recommends matching cache and VEP versions.
    """

    provider_id = "VEP"

    @property
    def provider_version(self) -> str:
        """The governed VEP release pinned by the execution contract.

        Annotation rows, replay checkpoints and the response provenance all
        carry this value, so it must be the contract's version, never a
        placeholder.
        """
        return str(self.contract.provider_version)

    capabilities = frozenset({ResourceCapability.ANNOTATION})
    supported_builds = frozenset({"GRCh37", "GRCh38"})

    def __init__(self, contract: ResourceExecutionContract):
        self.contract = contract
        toolchain = dict(contract.toolchain or {})
        self.binary = str(toolchain.get("vep_binary") or contract.location or "vep")
        self.cache_dir = str(toolchain.get("cache_dir") or "").strip()
        self.fasta = str(toolchain.get("fasta") or "").strip()
        # Set when the FASTA comes from the analysis's pinned reference package (its digest is already verified).
        self.fasta_sha256: str | None = None
        self.species = str(toolchain.get("species") or "homo_sapiens")
        self.cache_version = str(toolchain.get("cache_version") or "").strip()
        self.assembly = str(toolchain.get("assembly") or "").strip()
        self.cache_manifest = str(toolchain.get("cache_manifest") or "").strip()
        self.cache_manifest_sha256 = str(toolchain.get("cache_manifest_sha256") or "").strip().lower()
        self.cache_artifact_sha256 = str(toolchain.get("cache_artifact_sha256") or "").strip().lower()
        self.expected_binary_sha256 = str(toolchain.get("vep_binary_sha256") or "").strip().lower()
        self.extra_args = [str(x) for x in (toolchain.get("extra_args") or [])]
        self.dir_plugins, self.plugins = parse_vep_plugins(toolchain)
        self._runtime_checks: dict[str, dict[str, Any]] = {}
        self.persistent_execution_service = None
        # Set when the workflow runs several VEP processes side by side (one per partition), so each uses one CPU.
        self.fork_override: int | None = None
        self.persistent_artifact_publisher = None
        self.persistent_execution_required = False
        self._validate_toolchain()

    @classmethod
    def from_execution_contract(cls, contract: ResourceExecutionContract) -> "VEPProvider":
        if contract.provider_id != cls.provider_id:
            raise VEPProviderError(
                f"Execution provider {contract.provider_id!r} does not match VEP."
            )
        if contract.access_method.upper() not in {"LOCAL", "FILE", "LOCAL_ONLY"}:
            raise VEPProviderError(
                f"VEP laboratory execution requires LOCAL/FILE/LOCAL_ONLY access, got {contract.access_method!r}."
            )
        return cls(contract)

    def _validate_toolchain(self) -> None:
        if not self.cache_dir:
            raise VEPProviderError("VEP execution contract must declare cache_dir.")
        if not self.cache_version:
            raise VEPProviderError(
                "VEP execution contract must declare cache_version so the tool/cache pairing is explicit."
            )
        if not Path(self.binary).is_absolute():
            raise VEPProviderError("VEP execution contract must declare an absolute vep_binary path.")
        if not Path(self.cache_dir).is_absolute():
            raise VEPProviderError("VEP execution contract must declare an absolute cache_dir path.")
        if _canonical_assembly(self.assembly) is None:
            raise VEPProviderError("VEP execution contract must pin assembly to GRCh37 or GRCh38.")
        if not Path(self.cache_manifest).is_absolute():
            raise VEPProviderError("VEP execution contract must declare an absolute cache_manifest path.")
        for name, digest in (
            ("cache_manifest_sha256", self.cache_manifest_sha256),
            ("cache_artifact_sha256", self.cache_artifact_sha256),
            ("vep_binary_sha256", self.expected_binary_sha256),
        ):
            if not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise VEPProviderError(f"VEP execution contract must pin {name} as a SHA-256 digest.")
        if self.extra_args:
            forbidden = {
                "--input_file", "-i", "--output_file", "-o", "--cache_version",
                "--dir_cache", "--cache", "--offline", "--species", "--assembly", "--fasta",
                "--help", "-h", "--version", "--show_cache_info", "--config", "--plugin", "--custom",
                "--refseq", "--merged", "--everything", "--canonical", "--mane",
                "--symbol", "--transcript_version", "--hgvs", "--hgvsg",
                "--mane_select", "--dir_plugins",
            }
            if any(arg.split("=", 1)[0] in forbidden for arg in self.extra_args):
                raise VEPProviderError(
                    "VEP extra_args may not override governed input/output/cache arguments."
                )

    def validate_execution_contract(self, contract: ResourceExecutionContract) -> None:
        if contract.provider_id != self.provider_id:
            raise VEPProviderError("VEP provider identity mismatch.")
        if contract.access_method.upper() not in {"LOCAL", "FILE", "LOCAL_ONLY"}:
            raise VEPProviderError("VEP requires local execution.")
        if not contract.toolchain:
            raise VEPProviderError("VEP toolchain is missing from the governed execution contract.")

    def prepare_request(self, operation: str, inputs: dict[str, Any]) -> ProviderRequest:
        if operation != "annotate":
            raise VEPProviderError(f"Unsupported VEP operation: {operation}")
        variants = inputs.get("variants")
        if not isinstance(variants, list) or not variants:
            raise VEPProviderError("VEP annotate requires a non-empty variants list.")
        return ProviderRequest(
            operation="annotate",
            payload={"variants": variants, "genome_build": inputs.get("genome_build")},
            metadata={"provider": self.provider_id, "provider_version": self.contract.provider_version},
        )

    def execute(self, request: ProviderRequest) -> ProviderRawResult:
        variants = request.payload["variants"]
        build = _canonical_assembly(request.payload.get("genome_build") or self.assembly)
        if not build:
            raise VEPProviderError("VEP execution requires an explicit GRCh37/GRCh38 assembly.")
        with tempfile.TemporaryDirectory(prefix="siraloom-vep-") as tmp:
            input_vcf = Path(tmp) / "input.vcf"
            output_json = Path(tmp) / "output.json"
            lines = [
                "##fileformat=VCFv4.2",
                f"##reference={build}",
                "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO",
            ]
            for index, variant in enumerate(variants):
                lines.append(
                    f"{variant.chromosome}\t{variant.position}\tSIRALOOM_{index}\t"
                    f"{variant.reference}\t{variant.alternate}\t.\tPASS\t."
                )
            input_vcf.write_text("\n".join(lines) + "\n", encoding="utf-8")

            cmd = [
                self.binary,
                "--offline",
                "--cache",
                "--format", "vcf",
                "--json",
                "--force_overwrite",
                "--species", self.species,
                "--cache_version", self.cache_version,
                "--dir_cache", self.cache_dir,
                "--input_file", str(input_vcf),
                "--output_file", str(output_json),
                "--canonical",
                "--symbol",
                "--transcript_version",
                # VEP's documented pick order (MANE Select, MANE Plus Clinical, canonical, APPRIS, TSL,
                # biotype, CCDS, consequence rank, length) flags one consequence per variant; SIRALOOM uses
                # it only between genes the variant affects equally (see _select_display_transcript).
                "--flag_pick",
            ]
            cmd.extend(["--assembly", build])
            forks = self.fork_override or _vep_fork_count()
            if forks > 1 and len(variants) >= 2 * forks:
                cmd.extend(["--fork", str(forks)])
            annotation_options = ["--canonical", "--symbol", "--transcript_version", "--flag_pick"]
            if build == "GRCh38":
                # Ensembl documents MANE annotations for human GRCh38 only.
                cmd.append("--mane")
                annotation_options.append("--mane")
            if self.fasta:
                cmd.extend(["--fasta", self.fasta, "--hgvs", "--hgvsg"])
                annotation_options.extend(["--hgvs", "--hgvsg"])
            plugin_args = vep_plugin_arguments(self.dir_plugins, self.plugins)
            if plugin_args:
                cmd.extend(plugin_args)
                annotation_options.extend(f"--plugin {p['name']}" for p in self.plugins)
            cmd.extend(self.extra_args)

            if self.persistent_execution_service is not None:
                toolchain = dict(self.contract.toolchain or {})
                execution_profile_id = str(toolchain.get("execution_profile_id") or "").strip()
                if not execution_profile_id:
                    raise VEPProviderError(
                        "Persistent VEP execution requires an explicit execution_profile_id in the governed toolchain contract."
                    )
                from backend.app.domain.tool_execution import sha256_file as tool_sha256_file
                from backend.app.infrastructure.db.models import ExecutionEnvironmentRegistration
                environment_registration = self.persistent_execution_service.db.get(
                    ExecutionEnvironmentRegistration,
                    self.persistent_execution_service.environment_registration_id,
                )
                if environment_registration is None:
                    raise VEPProviderError("Persistent VEP execution environment registration is missing.")
                expected_version = str(toolchain.get("vep_version") or self.contract.provider_version)
                expected_version_match = _extract_vep_version(expected_version)
                if not expected_version_match:
                    raise VEPProviderError("Persistent VEP execution requires a parseable pinned vep_version.")
                runtime_path = tuple(
                    item for item in dict.fromkeys((str(Path(self.binary).parent), "/usr/bin", "/bin"))
                    if Path(item).is_dir()
                )
                profile = ToolIdentity(
                    tool_id="ensembl-vep",
                    version=expected_version_match,
                    profile_id=execution_profile_id,
                    executable=self.binary,
                    executable_sha256=self.expected_binary_sha256,
                    platform=current_platform_id(),
                    qualification_status="SOFTWARE_QUALIFIED",
                    version_args=("--help",),
                    version_output_contains=expected_version_match,
                    supported_operations=("annotate",),
                    runtime_image_digest=environment_registration.profile_json.get("runtime_image_digest"),
                    runtime_path=runtime_path,
                )
                input_digest = tool_sha256_file(input_vcf)
                cache_tree_digest = str(
                    (self._runtime_checks.get(build) or {}).get("cache_tree_sha256") or ""
                )
                if not re.fullmatch(r"[0-9a-f]{64}", cache_tree_digest):
                    raise VEPProviderError(
                        "Persistent VEP annotation requires the verified cache tree SHA-256."
                    )
                resource_bindings = (
                    ScientificResourceBinding(
                        resource_id=f"ensembl-vep-cache-manifest:{self.species}:{self.cache_version}:{build}",
                        version=self.cache_version,
                        sha256=self.cache_manifest_sha256,
                        assembly=build,
                        path=self.cache_manifest,
                    ),
                    ScientificResourceBinding(
                        resource_id=f"ensembl-vep-cache-tree:{self.species}:{self.cache_version}:{build}",
                        version=self.cache_version,
                        sha256=cache_tree_digest,
                        assembly=build,
                        path=self.cache_dir,
                    ),
                )
                if self.fasta:
                    resource_bindings += (
                        ScientificResourceBinding(
                            resource_id=f"reference-fasta:{build}",
                            version=build,
                            sha256=self.fasta_sha256 or tool_sha256_file(Path(self.fasta)),
                            assembly=build,
                            path=self.fasta,
                        ),
                    )
                stable_material = {
                    "analysis_id": str(self.persistent_execution_service.analysis_id),
                    "workflow_id": "annotate",
                    "operation": "annotate",
                    "provider_version": expected_version_match,
                    "assembly": build,
                    "input_sha256": input_digest,
                    "cache_tree_sha256": cache_tree_digest,
                    "argv": [
                        item.replace(str(input_vcf), "$INPUT:vep-input.vcf")
                        .replace(str(output_json), "$OUTPUT:vep-output.json")
                        for item in cmd[1:]
                    ],
                }
                execution_id = hashlib.sha256(
                    json.dumps(stable_material, sort_keys=True, separators=(",", ":")).encode("utf-8")
                ).hexdigest()[:32]
                tool_request = ToolExecutionRequest(
                    execution_id=execution_id,
                    organization_id=str(self.persistent_execution_service.organization_id),
                    workflow_id="annotate",
                    operation="annotate",
                    argv=tuple(cmd[1:]),
                    workspace=tmp,
                    inputs=(InputArtifact(name="vep-input.vcf", path=str(input_vcf), sha256=input_digest),),
                    outputs=(OutputArtifact(name="vep-output.json", path=str(output_json)),),
                    resources=resource_bindings,
                    timeout_seconds=_run_timeout_seconds(len(variants)),
                )
                try:
                    persistent_result = self.persistent_execution_service.execute(
                        profile,
                        tool_request,
                        artifact_publisher=self.persistent_artifact_publisher,
                    )
                except Exception as exc:
                    raise VEPProviderError(
                        f"Persistent VEP execution failed: {exc}",
                        retryable=bool(getattr(exc, "retryable", False)),
                    ) from exc
                stdout = persistent_result.result.stdout
                stderr = persistent_result.result.stderr
                execution_record_id = str(persistent_result.record_id)
            else:
                if self.persistent_execution_required:
                    raise VEPProviderError(
                        "This laboratory workflow requires persistent tool execution, but no qualified execution environment was configured."
                    )
                execution_record_id = None
                try:
                    # Preserve process-group termination for the legacy unregistered
                    # execution mode. Qualified lab workflows use the common executor.
                    completed = subprocess.Popen(
                        cmd,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                        start_new_session=True,
                    )
                    try:
                        stdout, stderr = completed.communicate(timeout=_run_timeout_seconds(len(variants)))
                    except subprocess.TimeoutExpired as exc:
                        try:
                            os.killpg(completed.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                        completed.wait()
                        raise VEPProviderError(
                            "VEP execution timed out and its process group was terminated.",
                            retryable=True,
                        ) from exc
                except FileNotFoundError as exc:
                    raise VEPProviderError(
                        f"VEP executable was not found: {self.binary}",
                        retryable=False,
                    ) from exc
                except subprocess.TimeoutExpired as exc:
                    raise VEPProviderError("VEP execution timed out.", retryable=True) from exc

            if execution_record_id is None and completed.returncode != 0:
                message = (stderr or stdout or "VEP failed").strip()[-4000:]
                # Stopped from outside: 128 + signal from a shell, or minus the signal from Python itself.
                killed = completed.returncode in {137, 143, -signal.SIGKILL, -signal.SIGTERM}
                raise VEPProviderError(
                    f"VEP exited with code {completed.returncode}: " + (
                        "it was stopped from outside, most often because the server ran out of memory. The step is repeated. "
                        if killed else "") + message,
                    retryable=killed,
                )

            if not output_json.exists():
                raise VEPProviderError("VEP completed without producing its governed JSON output.")

            raw_text = output_json.read_text(encoding="utf-8")
            response_sha256 = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
            records: list[dict[str, Any]] = []
            for line in raw_text.splitlines():
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError as exc:
                    raise VEPProviderError("VEP returned a non-JSON record in JSON mode.") from exc

            # VEP lists the records it could not annotate in <output>_warnings.txt ("line N skipped (...
            # SIRALOOM_k ...): reason"). Keep the reason per submitted record for the quarantine decision.
            skipped_reasons: dict[int, str] = {}
            warnings_file = Path(f"{output_json}_warnings.txt")
            if warnings_file.exists():
                for warning in warnings_file.read_text(encoding="utf-8", errors="replace").splitlines():
                    found = re.search(r"skipped \(.*?\bSIRALOOM_(\d+)\b.*?\):\s*(.*)$", warning)
                    if found:
                        skipped_reasons[int(found.group(1))] = found.group(2).strip()[:300]

            return ProviderRawResult(
                operation="annotate",
                payload=records,
                response_sha256=response_sha256,
                metadata={
                    "vep_skipped_reasons": skipped_reasons,
                    "observed_at": datetime.now(timezone.utc).isoformat(),
                    "command_provider": self.provider_id,
                    "assembly": build,
                    "cache_version": self.cache_version,
                    "annotation_options": annotation_options,
                    "tool_execution_record_id": execution_record_id,
                },
            )

    def validate_response(self, result: ProviderRawResult) -> None:
        if not isinstance(result.payload, list):
            raise VEPProviderError("VEP JSON response must be a list of records.")
        for record in result.payload:
            if not isinstance(record, dict):
                raise VEPProviderError("VEP JSON response contains a non-object record.")
            transcript_consequences = record.get("transcript_consequences")
            if transcript_consequences is not None and (
                not isinstance(transcript_consequences, list)
                or any(not isinstance(item, dict) for item in transcript_consequences)
            ):
                raise VEPProviderError(
                    "VEP transcript_consequences must be a list of objects when present."
                )

    def normalize_result(
        self,
        result: ProviderRawResult,
        *,
        inputs: dict[str, Any],
    ) -> ProviderNormalizedResult:
        self.validate_response(result)
        variants = inputs["variants"]
        normalized: list[dict[str, Any]] = []
        variant_keys = [
            f"{v.chromosome}:{v.position}:{v.reference}:{v.alternate}"
            for v in variants
        ]
        if len(set(variant_keys)) != len(variant_keys):
            raise VEPProviderError("VEP request contains duplicate normalized alleles.")
        by_key = dict(zip(variant_keys, variants, strict=True))
        index_by_key = {key: index for index, key in enumerate(variant_keys)}
        by_input_index: dict[int, CanonicalVariant] = dict(enumerate(variants))
        observed_indices: set[int] = set()
        for record in result.payload:
            input_text = record.get("input")
            input_fields = str(input_text).split() if isinstance(input_text, str) else []
            if input_fields:
                # VEP trims shared VCF anchor bases in its consequence coordinates
                # (for example, VCF ACT>A is reported at CT/- one base later).
                # Join on the submitted record identity, then verify its original
                # allele fields against the request before accepting the result.
                if len(input_fields) < 5:
                    raise VEPProviderError("VEP input identity is malformed or incomplete.")
                input_chrom, input_pos, input_id, input_ref, input_alt = input_fields[:5]
                match = re.fullmatch(r"SIRALOOM_(\d+)", input_id)
                record_id = record.get("id")
                if record_id not in (None, "", input_id):
                    raise VEPProviderError("VEP result ID conflicts with its submitted input identity.")
                if not match:
                    raise VEPProviderError("VEP result does not retain its SIRALOOM input record identity.")
                input_index = int(match.group(1))
                original = by_input_index.get(input_index)
                if original is None or input_index in observed_indices:
                    raise VEPProviderError("VEP returned an unknown or duplicate submitted input identity.")
                if (
                    _canonical_contig(input_chrom) != _canonical_contig(original.chromosome)
                    or input_pos != str(original.position)
                    or input_ref.upper() != original.reference.upper()
                    or input_alt.upper() != original.alternate.upper()
                ):
                    raise VEPProviderError("VEP submitted input alleles do not match the requested normalized allele.")
            else:
                # Retain compatibility with exact-allele provider fixtures and
                # older VEP JSON, but do not guess through indel representation
                # shifts: only a complete exact output allele can use this path.
                start = record.get("start")
                seq_region = record.get("seq_region_name")
                allele_string = str(record.get("allele_string") or "")
                ref = allele_string.split("/", 1)[0] if "/" in allele_string else None
                alt = allele_string.split("/", 1)[1] if "/" in allele_string else None
                key = f"{seq_region}:{start}:{ref}:{alt}" if ref and alt else None
                if key is None or key not in by_key:
                    raise VEPProviderError(
                        "VEP returned a record that does not match a requested normalized allele."
                    )
                original = by_key[key]
                input_index = index_by_key[key]
                if input_index in observed_indices:
                    raise VEPProviderError("VEP returned duplicate records for a requested normalized allele.")

            observed_indices.add(input_index)

            transcripts = record.get("transcript_consequences") or []
            selected, selection_status = self._select_display_transcript(transcripts)
            normalized.append({
                "chr": original.chromosome,
                "pos": original.position,
                "ref": original.reference,
                "alt": original.alternate,
                "genome": original.genome_build,
                "gene_symbol": selected.get("gene_symbol") or selected.get("symbol"),
                "gene": selected.get("gene_id"),
                "transcript": selected.get("transcript_id"),
                "effect": ",".join(selected.get("consequence_terms") or []) or _non_transcript_effect(record),
                "consequences": transcripts,
                "hgvsc": selected.get("hgvsc"),
                "hgvsp": selected.get("hgvsp"),
                "canonical": bool(selected.get("canonical")),
                "mane_select": selected.get("mane_select"),
                "mane_plus_clinical": selected.get("mane_plus_clinical"),
                **({"predictors": plugin_predictions(selected or _intergenic(record), self.plugins)} if self.plugins else {}),
                "transcript_selection": {
                    "status": selection_status,
                    "policy": "MANE_SELECT_ELSE_CANONICAL_PER_GENE_THEN_MOST_SEVERE_CONSEQUENCE",
                    "selected_transcript_id": selected.get("transcript_id"),
                },
                "_siraloom_annotation_provenance": {
                    "provider": self.provider_id,
                    "provider_version": self.contract.provider_version,
                    "observed_at": result.metadata.get("observed_at"),
                    "response_sha256": result.response_sha256,
                    "assembly": inputs.get("genome_build"),
                    "cache_version": self.cache_version,
                    "plugins": [{"name": p["name"], "version": p["version"], "module_sha256": p["module_sha256"],
                                 "files_sha256": p["files_sha256"]} for p in self.plugins],
                    "annotation_options": result.metadata.get("annotation_options", []),
                    "runtime_check": result.metadata.get("runtime_check"),
                    # Of this batch: answers VEP gave earlier under the same configuration, and how many it repeated now.
                    **({"answers_reused": result.metadata["answers_reused"], "answers_checked_again": result.metadata["answers_checked_again"]}
                       if result.metadata.get("answers_reused") else {}),
                    "tool_execution_record_id": result.metadata.get("tool_execution_record_id"),
                },
            })

        expected = set(by_input_index)
        missing = sorted(expected - observed_indices)
        extra = observed_indices - expected
        skipped_reasons = result.metadata.get("vep_skipped_reasons") or {}
        allowed = max(QUARANTINE_MIN_RECORDS, int(len(expected) * QUARANTINE_MAX_FRACTION))
        unexplained = [index for index in missing if index not in skipped_reasons]
        if extra or unexplained or len(missing) > allowed:
            # Records VEP left out without saying why, or more than the bounded share, mean something systematic
            # (wrong build, cache or input): stop instead of quietly losing variants.
            raise VEPProviderError(
                f"VEP result set does not match the requested batch; "
                f"missing={len(missing)} (unexplained={len(unexplained)}, allowed={allowed}), extra={len(extra)}"
            )
        for index in missing:
            # Bounded quarantine: a record VEP declined, with its stated reason, is kept as an explicit
            # "not annotated" row so it is counted, shown and reported, and the rest of the genome goes on.
            original = by_input_index[index]
            normalized.append({
                "chr": original.chromosome,
                "pos": original.position,
                "ref": original.reference,
                "alt": original.alternate,
                "genome": original.genome_build,
                "gene_symbol": None,
                "gene": None,
                "transcript": None,
                "effect": "annotation_not_available",
                "consequences": [],
                "hgvsc": None,
                "hgvsp": None,
                "canonical": False,
                "mane_select": None,
                "annotation_quarantine": {
                    "status": "TOOL_SKIPPED",
                    "tool": "ensembl-vep",
                    "reason": skipped_reasons[index],
                },
                "transcript_selection": {"status": "NOT_ANNOTATED", "policy": None, "selected_transcript_id": None},
                "_siraloom_annotation_provenance": {
                    "provider": self.provider_id,
                    "provider_version": self.contract.provider_version,
                    "observed_at": result.metadata.get("observed_at"),
                    "response_sha256": result.response_sha256,
                    "assembly": inputs.get("genome_build"),
                    "cache_version": self.cache_version,
                    "tool_execution_record_id": result.metadata.get("tool_execution_record_id"),
                },
            })
        return ProviderNormalizedResult("annotate", tuple(normalized), result.metadata)

    def verify_plugins(self) -> dict[str, Any]:
        """Qualification preflight: every plugin module and score file exists and matches its pinned SHA-256."""
        evidence: list[dict[str, Any]] = []
        for plugin in self.plugins:
            module = Path(str(self.dir_plugins)) / f"{plugin['name']}.pm"
            if not module.is_file():
                raise VEPProviderError(f"VEP plugin module missing: {module}")
            if _sha256_path(module) != plugin["module_sha256"]:
                raise VEPProviderError(f"VEP plugin module {module.name} does not match its pinned SHA-256")
            files = {}
            for key, path in plugin["files"].items():
                target = Path(path)
                if not target.is_file():
                    raise VEPProviderError(f"VEP plugin {plugin['name']} file missing: {path}")
                index = [str(target) + suffix for suffix in (".tbi", ".csi") if Path(str(target) + suffix).is_file()]
                if not index:
                    raise VEPProviderError(f"VEP plugin {plugin['name']} file {target.name} has no tabix index")
                if _sha256_path(target) != plugin["files_sha256"][key]:
                    raise VEPProviderError(f"VEP plugin {plugin['name']} file {target.name} does not match its pinned SHA-256")
                files[key] = {"path": path, "sha256": plugin["files_sha256"][key], "index": index[0]}
            evidence.append({"name": plugin["name"], "module": str(module), "files": files, "status": "VERIFIED"})
        return {"status": "VERIFIED" if evidence else "NOT_CONFIGURED", "plugins": evidence}

    @staticmethod
    def _select_display_transcript(transcripts: list[dict[str, Any]]) -> tuple[dict[str, Any], str]:
        """The transcript the variant is shown and classified on.

        Each gene is represented by its MANE Select transcript, else by its canonical one. About 70 disease genes have a
        second official transcript (MANE Plus Clinical) because known disease variants are missed on the first one
        (CACNA1C exon 8A, SCN2A, CDKN2A p14ARF): it is used when it is damaged more. When several genes are
        represented, the one the variant damages most is used. VEP's own pick orders transcripts by quality before
        consequence, so it can name a neighbor the variant only lies beside: CDK10 c.609-1G>A was reported as
        "downstream of SPATA2L" and never reached the reviewer. The pick only decides between equal consequences.
        """
        from backend.app.domain.candidate_scope import disease_rna_promoter
        from backend.app.domain.consequence_severity import severity

        mane_select = [item for item in transcripts if item.get("mane_select")]
        mane_genes = {_gene_of(item) for item in mane_select}
        plus_clinical = [item for item in transcripts if item.get("mane_plus_clinical") and not item.get("mane_select")]
        mane_genes |= {_gene_of(item) for item in plus_clinical}
        canonical = [item for item in transcripts if item.get("canonical") and not item.get("mane_select")
                     and not item.get("mane_plus_clinical")
                     and _gene_of(item) not in mane_genes]
        main = bool(mane_select or plus_clinical or canonical)
        if not main:
            # Only other transcripts reach here (APC promoter 1B): the gene must be named all the same.
            canonical = [item for item in transcripts if _gene_name(item) and item.get("consequence_terms")]
            if not canonical:
                return {}, "NO_PREFERRED_TRANSCRIPT"
            canonical = [item for item in canonical if "NMD_transcript_variant" not in item["consequence_terms"]] or canonical

        def rank(item: dict[str, Any]) -> tuple[int, bool, int]:
            impact, order = severity(item.get("consequence_terms"), item.get("gene_symbol") or item.get("symbol"))
            return impact, bool(item.get("mane_select")), order

        if not main:
            best = max(map(rank, canonical))
            return min((item for item in canonical if rank(item) == best),
                       key=lambda item: str(item.get("transcript_id") or "")), "SELECTED_OTHER_TRANSCRIPT"
        # Ensembl's read-through models have no gene name. Beside a named gene that contains the variant they would only
        # hide it: CPT2 1:53210207 TGAACCC>T was shown without any gene.
        if any(_gene_name(item) and _inside_gene(item) for item in mane_select + plus_clinical + canonical):
            canonical = [item for item in canonical if _gene_name(item)]
        promoter = disease_rna_promoter({"hgvs_consequences": transcripts})
        if promoter and max(map(rank, mane_select + plus_clinical + canonical))[0] == 0:
            # Beside every gene: the RNA gene that starts here is the one it can harm (RMRP, not its neighbour CCDC107).
            rna = [item for item in mane_select + canonical if _gene_name(item).upper() == promoter]
            if rna:
                return rna[0], "SELECTED_RNA_GENE_THAT_STARTS_HERE"
        candidates = mane_select + plus_clinical + canonical
        best = max(map(rank, candidates))
        chosen = [item for item in candidates if rank(item) == best]
        kind = ("MANE_SELECT" if best[1] else
                "MANE_PLUS_CLINICAL" if any(item.get("mane_plus_clinical") for item in chosen) else "CANONICAL")
        if len(chosen) > 1:
            picked = [item for item in chosen if item.get("pick")]
            if len(picked) == 1:
                return picked[0], f"SELECTED_{kind}_BY_VEP_PICK"
            if not all(item.get("consequence_terms") for item in chosen):
                return {}, f"AMBIGUOUS_{kind}"
            # Equal consequences in several genes: one is shown, the others stay listed as overlapping genes.
            return min(chosen, key=lambda item: str(item.get("transcript_id") or "")), f"SELECTED_{kind}_AMONG_EQUAL_GENES"
        if len(candidates) == 1 or len(mane_select) == 1 and best[1] or kind == "MANE_PLUS_CLINICAL" \
                or not mane_select and not plus_clinical and len(canonical) == 1:
            return chosen[0], f"SELECTED_{kind}"
        return chosen[0], f"SELECTED_{kind}_BY_CONSEQUENCE"

    def to_evidence(
        self,
        normalized: ProviderNormalizedResult,
        *,
        inputs: dict[str, Any],
    ) -> ProviderEvidenceResult:
        return ProviderEvidenceResult(
            evidence=tuple({
                "type": "CONSEQUENCE",
                "observation": item,
                "source": self.provider_id,
                "source_version": self.contract.provider_version,
            } for item in normalized.observations),
        )

    def annotate(self, variants: list[CanonicalVariant], context: dict[str, Any]) -> list[dict[str, Any]]:
        genome_build = _canonical_assembly(context.get("genome_build") or context.get("genome"))
        if not genome_build:
            raise VEPProviderError("VEP annotation requires an explicit GRCh37/GRCh38 assembly.")
        runtime_check = self.verify_local_runtime(genome_build)
        # The same normalized allele can occur twice in one batch (found on a DRAGEN whole genome: overlapping
        # records that normalize to one allele). Annotation depends only on the allele, so it is annotated once;
        # the workflow stores one annotation per canonical variant.
        unique: dict[str, CanonicalVariant] = {}
        for variant in variants:
            unique.setdefault(f"{variant.chromosome}:{variant.position}:{variant.reference}:{variant.alternate}", variant)
        request = self.prepare_request(
            "annotate",
            {"variants": list(unique.values()), "genome_build": context.get("genome_build") or context.get("genome")},
        )
        store = self._answer_store(genome_build)
        raw = self.execute(request) if store is None else self._execute_with_stored_answers(request, store)
        raw.metadata["runtime_check"] = runtime_check
        normalized = self.normalize_result(raw, inputs=request.payload)
        return list(normalized.observations)

    def _answer_store(self, build: str):
        """Where VEP's answers of exactly this configuration are kept; None when they may not or cannot be reused."""
        from backend.app.config import settings

        if settings.annotation_reuse_max_gb <= 0 or self.persistent_execution_service is not None or self.persistent_execution_required:
            return None
        if self.fasta and not self.fasta_sha256:
            return None   # the genome sequence is not identified by its checksum
        from backend.app.adapters.annotation.vep_reuse import AnswerStore

        return AnswerStore(settings.resource_cache_root, {
            "provider": self.provider_id, "version": self.provider_version, "program_sha256": self.expected_binary_sha256,
            "species": self.species, "assembly": build, "cache_version": self.cache_version,
            "cache_sha256": [self.cache_manifest_sha256, self.cache_artifact_sha256], "fasta_sha256": self.fasta_sha256,
            "plugins": [{"name": p["name"], "module": p["module_sha256"], "files": p["files_sha256"]} for p in self.plugins],
            "options": ["canonical", "symbol", "transcript_version", "flag_pick", "mane", "hgvs", "hgvsg", *self.extra_args],
        }, max_bytes=int(settings.annotation_reuse_max_gb * 1024 ** 3), min_free_bytes=50 * 1024 ** 3)

    def _execute_with_stored_answers(self, request: ProviderRequest, store) -> ProviderRawResult:
        """Ask VEP only for alleles it has not answered yet, and for some of the others as a check (see vep_reuse)."""
        from backend.app.adapters.annotation.vep_reuse import CHECKED_AGAIN, comparable

        variants = request.payload["variants"]
        alleles = [(str(v.chromosome), int(v.position), v.reference, v.alternate) for v in variants]
        stored = store.read(alleles)
        checked = set(random.sample(sorted(stored), min(CHECKED_AGAIN, len(stored))))
        asked = [i for i, allele in enumerate(alleles) if allele not in stored or allele in checked]
        raw = self.execute(ProviderRequest(operation=request.operation, metadata=request.metadata,
                                           payload={**request.payload, "variants": [variants[i] for i in asked]}))
        self.validate_response(raw)
        answers: dict[tuple, dict] = {}
        for record in raw.payload:
            fields = str(record.get("input") or "").split()
            match = re.fullmatch(r"SIRALOOM_(\d+)", fields[2]) if len(fields) >= 5 else None
            if not match or int(match.group(1)) >= len(asked):
                return self.execute(request)   # an answer that does not say which allele it is for cannot be kept
            answers[alleles[asked[int(match.group(1))]]] = record
        if any(comparable(answers.get(allele)) != comparable(stored[allele]) for allele in checked):
            logger.error("VEP does not repeat a stored answer: the stored answers are discarded and the batch is annotated anew")
            store.discard()
            return self.execute(request)
        store.write({allele: record for allele, record in answers.items() if allele not in stored})
        records = []
        for index, allele in enumerate(alleles):
            record = answers.get(allele) or stored.get(allele)
            if record is not None:
                name = f"SIRALOOM_{index}"
                records.append({**record, "id": name, "input": "\t".join((allele[0], str(allele[1]), name, allele[2], allele[3], ".", "PASS", "."))})
        skipped = {asked[i]: reason for i, reason in (raw.metadata.get("vep_skipped_reasons") or {}).items() if i < len(asked)}
        text = "\n".join(json.dumps(r, sort_keys=True, separators=(",", ":")) for r in records)
        return ProviderRawResult(
            operation=raw.operation, payload=records, response_sha256=hashlib.sha256(text.encode()).hexdigest(),
            metadata={**raw.metadata, "vep_skipped_reasons": skipped, "answers_reused": len(stored) - len(checked),
                      "answers_checked_again": len(checked)})

    def _run_runtime_check_command(
        self,
        command: list[str],
        *,
        assembly: str,
        operation_label: str,
        timeout_seconds: int,
        resources: tuple[ScientificResourceBinding, ...] = (),
    ):
        """Run VEP runtime/cache attestation through the durable executor when assigned."""
        if self.persistent_execution_service is None:
            return subprocess.run(
                command, check=False, capture_output=True, text=True, timeout=timeout_seconds
            )

        from uuid import uuid4

        from backend.app.infrastructure.db.models import ExecutionEnvironmentRegistration

        toolchain = self.contract.toolchain or {}
        expected_version = str(toolchain.get("vep_version") or self.contract.provider_version)
        expected_version_match = _extract_vep_version(expected_version)
        execution_profile_id = str(toolchain.get("execution_profile_id") or "")
        if not expected_version_match or not execution_profile_id:
            raise VEPProviderError(
                "Persistent VEP runtime checks require pinned vep_version and execution_profile_id."
            )
        registration = self.persistent_execution_service.db.get(
            ExecutionEnvironmentRegistration,
            self.persistent_execution_service.environment_registration_id,
        )
        if registration is None:
            raise VEPProviderError("Persistent VEP execution environment registration is missing.")
        runtime_path = tuple(
            item for item in dict.fromkeys((str(Path(self.binary).parent), "/usr/bin", "/bin"))
            if Path(item).is_dir()
        )
        profile = ToolIdentity(
            tool_id="ensembl-vep",
            version=expected_version_match,
            profile_id=execution_profile_id,
            executable=self.binary,
            executable_sha256=self.expected_binary_sha256,
            platform=current_platform_id(),
            qualification_status="SOFTWARE_QUALIFIED",
            version_args=("--help",),
            version_output_contains=expected_version_match,
            supported_operations=("validate", "annotate"),
            runtime_image_digest=registration.profile_json.get("runtime_image_digest"),
            runtime_path=runtime_path,
        )
        with tempfile.TemporaryDirectory(prefix="siraloom-vep-preflight-") as workspace:
            request = ToolExecutionRequest(
                execution_id=f"vep-{operation_label}-{uuid4().hex}",
                organization_id=str(self.persistent_execution_service.organization_id),
                workflow_id="annotate",
                operation="validate",
                argv=tuple(command[1:]),
                workspace=workspace,
                resources=resources,
                timeout_seconds=timeout_seconds,
            )
            try:
                persistent = self.persistent_execution_service.execute(profile, request)
            except Exception as exc:
                raise VEPProviderError(
                    f"Persistent VEP {operation_label} check failed: {exc}",
                    retryable=bool(getattr(exc, "retryable", False)),
                ) from exc
        provenance = persistent.result.provenance
        return subprocess.CompletedProcess(
            args=command,
            returncode=provenance.exit_code,
            stdout=persistent.result.stdout,
            stderr=persistent.result.stderr,
        )

    def verify_local_runtime(self, genome_build: str | None) -> dict[str, Any]:
        """Verify the configured VEP binary and cache before scientific execution.

        This check is intentionally performed by the real annotation entry point,
        not inferred from a registered path or a resource's declared version.
        """
        assembly = _canonical_assembly(genome_build or self.assembly)
        if not assembly:
            raise VEPProviderError("VEP runtime verification requires an explicit GRCh37/GRCh38 assembly.")
        if assembly not in self.supported_builds:
            raise VEPProviderError(f"VEP does not support assembly {assembly!r}.")
        configured_assembly = _canonical_assembly(self.assembly)
        if configured_assembly and configured_assembly != assembly:
            raise VEPProviderError(
                f"VEP resource assembly {configured_assembly} does not match analysis assembly {assembly}."
            )
        if assembly in self._runtime_checks:
            return dict(self._runtime_checks[assembly])

        cache_manifest_check = self._verify_cache_manifest(assembly)
        try:
            binary_sha256_before = _sha256_file(Path(self.binary))
        except OSError as exc:
            raise VEPProviderError(f"VEP executable is unavailable for checksum verification: {self.binary}") from exc
        if binary_sha256_before != self.expected_binary_sha256:
            raise VEPProviderError("VEP binary SHA-256 does not match the governed execution contract.")

        expected_version = str(
            (self.contract.toolchain or {}).get("vep_version")
            or self.contract.provider_version
        ).strip()
        expected_full_version = _extract_vep_version(expected_version)
        if not expected_full_version:
            raise VEPProviderError(
                "VEP execution contract must pin a parseable tool version in provider_version or toolchain.vep_version."
            )
        try:
            version_result = self._run_runtime_check_command(
                [self.binary, "--help"],
                assembly=assembly,
                operation_label="version",
                timeout_seconds=30,
            )
        except subprocess.TimeoutExpired as exc:
            raise VEPProviderError("VEP version check timed out.", retryable=True) from exc
        except OSError as exc:
            raise VEPProviderError(f"VEP executable is unavailable: {self.binary}") from exc
        if version_result.returncode != 0:
            raise VEPProviderError(
                "VEP version check failed: "
                + (version_result.stderr or version_result.stdout or "no diagnostic").strip()[-2000:]
            )
        version_output = "\n".join((version_result.stdout or "", version_result.stderr or "")).strip()
        actual_version = _extract_vep_version(version_output)
        expected_release = _version_release(expected_version)
        if expected_release is None:
            raise VEPProviderError(
                "VEP execution contract must pin a parseable tool version in provider_version or toolchain.vep_version."
            )
        if actual_version is None:
            raise VEPProviderError("VEP --help returned output without a parseable release version.")
        expected_full_version = _extract_vep_version(expected_version)
        version_matches = (
            actual_version == expected_full_version
            if expected_full_version and "." in expected_full_version
            else _version_release(actual_version) == expected_release
        )
        if not version_matches:
            raise VEPProviderError(
                f"VEP binary release {actual_version} does not match governed release {expected_version}."
            )

        cache_command = [
            self.binary,
            "--offline",
            "--cache",
            "--species",
            self.species,
            "--cache_version",
            self.cache_version,
            "--dir_cache",
            self.cache_dir,
            "--assembly",
            assembly,
            "--show_cache_info",
        ]
        cache_resources = (
            ScientificResourceBinding(
                resource_id=f"ensembl-vep-cache-manifest:{self.species}:{self.cache_version}:{assembly}",
                version=self.cache_version,
                sha256=self.cache_manifest_sha256,
                assembly=assembly,
                path=self.cache_manifest,
            ),
            ScientificResourceBinding(
                resource_id=f"ensembl-vep-cache-tree:{self.species}:{self.cache_version}:{assembly}",
                version=self.cache_version,
                sha256=cache_manifest_check["tree_sha256"],
                assembly=assembly,
                path=self.cache_dir,
            ),
        )
        try:
            cache_result = self._run_runtime_check_command(
                cache_command,
                assembly=assembly,
                operation_label="cache",
                timeout_seconds=120,
                resources=cache_resources,
            )
        except subprocess.TimeoutExpired as exc:
            raise VEPProviderError(
                "VEP offline cache verification timed out.", retryable=True
            ) from exc
        except OSError as exc:
            raise VEPProviderError(f"VEP cache verification could not start: {self.binary}") from exc
        cache_output = "\n".join((cache_result.stdout or "", cache_result.stderr or "")).strip()
        if cache_result.returncode != 0 or not cache_output:
            raise VEPProviderError(
                "VEP could not load the governed cache offline: "
                + (cache_output or "no cache information was returned")[-2000:]
            )
        try:
            binary_sha256_after = _sha256_file(Path(self.binary))
        except OSError as exc:
            raise VEPProviderError("VEP binary could not be checksummed after runtime verification.") from exc
        if binary_sha256_after != binary_sha256_before:
            raise VEPProviderError("VEP executable changed during runtime verification.")

        runtime_check = {
            "status": "VERIFIED",
            "assembly": assembly,
            "vep_version": actual_version,
            "expected_vep_version": expected_version,
            "cache_version": self.cache_version,
            "vep_binary_sha256": binary_sha256_after,
            "cache_manifest_sha256": cache_manifest_check["manifest_sha256"],
            "cache_tree_sha256": cache_manifest_check["tree_sha256"],
            "cache_artifact_sha256": cache_manifest_check["source_artifact_sha256"],
            "cache_info_sha256": hashlib.sha256(cache_output.encode("utf-8")).hexdigest(),
            "verified_at": datetime.now(timezone.utc).isoformat(),
        }
        self._runtime_checks[assembly] = runtime_check
        return dict(runtime_check)

    def _verify_cache_manifest(self, assembly: str) -> dict[str, str]:
        manifest_path = Path(self.cache_manifest)
        cache_root = Path(self.cache_dir)
        if cache_root.is_symlink():
            raise VEPProviderError("VEP cache directory cannot be a symlink.")
        if not manifest_path.is_file() or manifest_path.is_symlink():
            raise VEPProviderError("VEP cache manifest is missing or is not a regular file.")
        try:
            resolved_root = cache_root.resolve(strict=True)
            resolved_manifest = manifest_path.resolve(strict=True)
        except OSError as exc:
            raise VEPProviderError("VEP cache or manifest path is unavailable.") from exc
        if not resolved_root.is_dir() or resolved_manifest.is_relative_to(resolved_root):
            raise VEPProviderError("VEP cache manifest must be a file outside the cache directory.")
        try:
            manifest_sha256 = _sha256_file(resolved_manifest)
            if manifest_sha256 != self.cache_manifest_sha256:
                raise VEPProviderError("VEP cache manifest SHA-256 does not match the governed contract.")
            document = json.loads(resolved_manifest.read_text(encoding="utf-8"))
        except VEPProviderError:
            raise
        except (OSError, UnicodeError, ValueError) as exc:
            raise VEPProviderError("VEP cache manifest is unreadable or invalid JSON.") from exc
        if not isinstance(document, dict) or document.get("schema") != "siraloom.vep-cache-manifest.v1":
            raise VEPProviderError("VEP cache manifest has an unsupported schema.")
        if str(document.get("cache_version") or "") != self.cache_version:
            raise VEPProviderError("VEP cache manifest release does not match the execution contract.")
        if str(document.get("species") or "") != self.species:
            raise VEPProviderError("VEP cache manifest species does not match the execution contract.")
        if _canonical_assembly(str(document.get("assembly") or "")) != assembly:
            raise VEPProviderError("VEP cache manifest assembly does not match the analysis assembly.")
        source_artifact_sha256 = str(document.get("source_artifact_sha256") or "").lower()
        if source_artifact_sha256 != self.cache_artifact_sha256:
            raise VEPProviderError("VEP cache manifest does not identify the governed cache artifact digest.")
        entries = document.get("files")
        if not isinstance(entries, list) or not entries:
            raise VEPProviderError("VEP cache manifest must list at least one cache file.")

        expected: dict[str, tuple[str, int]] = {}
        for entry in entries:
            if not isinstance(entry, dict):
                raise VEPProviderError("VEP cache manifest file entries must be objects.")
            relative = str(entry.get("path") or "")
            parsed = PurePosixPath(relative)
            digest = str(entry.get("sha256") or "").lower()
            size = entry.get("size_bytes")
            if (
                not relative
                or parsed.is_absolute()
                or any(part in {"", ".", ".."} for part in parsed.parts)
                or parsed.as_posix() != relative
                or not re.fullmatch(r"[0-9a-f]{64}", digest)
                or isinstance(size, bool)
                or not isinstance(size, int)
                or size < 0
                or relative in expected
            ):
                raise VEPProviderError("VEP cache manifest contains an invalid or duplicate file entry.")
            expected[relative] = (digest, size)

        actual_paths: set[str] = set()
        actual_entries: list[dict[str, Any]] = []
        try:
            for path in resolved_root.rglob("*"):
                if path.is_symlink():
                    raise VEPProviderError("VEP cache contains a symlink, which is not permitted by its manifest.")
                mode = path.stat(follow_symlinks=False).st_mode
                if stat.S_ISDIR(mode):
                    continue
                if not stat.S_ISREG(mode):
                    raise VEPProviderError("VEP cache contains a non-regular filesystem entry.")
                relative = path.relative_to(resolved_root).as_posix()
                actual_paths.add(relative)
                if relative not in expected:
                    raise VEPProviderError(f"VEP cache contains an unlisted file: {relative}")
                digest = _sha256_file(path)
                size = path.stat().st_size
                actual_entries.append({"path": relative, "sha256": digest, "size_bytes": size})
                if expected.get(relative) != (digest, size):
                    raise VEPProviderError(f"VEP cache file does not match its manifest: {relative}")
        except VEPProviderError:
            raise
        except OSError as exc:
            raise VEPProviderError("VEP cache could not be read for manifest verification.") from exc
        if actual_paths != set(expected):
            raise VEPProviderError(
                "VEP cache file set does not match its manifest "
                f"(missing={len(set(expected) - actual_paths)}, extra={len(actual_paths - set(expected))})."
            )
        canonical = json.dumps(
            {
                "schema": "siraloom.vep-cache-manifest.v1",
                "cache_version": self.cache_version,
                "species": self.species,
                "assembly": assembly,
                "source_artifact_sha256": source_artifact_sha256,
                "files": sorted(actual_entries, key=lambda item: item["path"]),
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return {
            "manifest_sha256": manifest_sha256,
            "tree_sha256": hashlib.sha256(canonical).hexdigest(),
            "source_artifact_sha256": source_artifact_sha256,
        }


def _canonical_assembly(value: str | None) -> str | None:
    normalized = str(value or "").strip().casefold()
    if normalized in {"grch37", "hg19"}:
        return "GRCh37"
    if normalized in {"grch38", "hg38"}:
        return "GRCh38"
    return None


def _canonical_contig(value: str) -> str:
    normalized = value.strip()
    if normalized.casefold().startswith("chr"):
        normalized = normalized[3:]
    return normalized.casefold()


def _extract_vep_version(value: str) -> str | None:
    match = re.search(
        r"(?:ensembl[- ]vep|\bvep)(?:\s+version)?\s*[/=:v-]?\s*(\d+(?:\.\d+)*)",
        value,
        flags=re.IGNORECASE,
    )
    if match:
        return match.group(1)
    match = re.search(r"\b(\d+(?:\.\d+)*)\b", value)
    return match.group(1) if match else None


def _version_release(value: str) -> str | None:
    match = re.search(r"\d+", value)
    return match.group(0) if match else None


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _inside_gene(item: dict[str, Any]) -> bool:
    return bool(set(item.get("consequence_terms") or []) - {"upstream_gene_variant", "downstream_gene_variant", "intergenic_variant"})


def _gene_name(item: dict[str, Any]) -> str:
    return str(item.get("gene_symbol") or item.get("symbol") or "")


def _gene_of(item: dict[str, Any]) -> str:
    return str(item.get("gene_id") or item.get("gene_symbol") or item.get("symbol") or item.get("transcript_id") or "")


def _non_transcript_effect(record: dict) -> str:
    """Consequence of an allele that overlaps no transcript (VEP intergenic or regulatory output).

    VEP reports these outside transcript_consequences; without them the variant would look
    unannotated and be kept as a candidate for classification.
    """
    terms: list[str] = []
    for key in ("intergenic_consequences", "regulatory_feature_consequences", "motif_feature_consequences"):
        for item in record.get(key) or []:
            if isinstance(item, dict):
                terms.extend(str(t) for t in item.get("consequence_terms") or [] if t)
    if not terms and record.get("most_severe_consequence"):
        terms.append(str(record["most_severe_consequence"]))
    return ",".join(dict.fromkeys(terms))
