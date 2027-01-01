"""Exomiser phenotype prioritisation (Monarch Initiative; AGPL-3.0; https://github.com/exomiser/Exomiser).

SIRALOOM does not compute phenotype similarity itself. It runs the laboratory's
governed Exomiser installation (CLI jar + matching data release) on the case VCF
with the case's HPO terms, and records Exomiser's own gene-level scores verbatim
with the exact software and data versions.

Exomiser 15.x CLI (``analyse`` command, checked against ``exomiser-cli-15.1.0 analyse --help``):
``--sample`` (phenopacket with HPO terms), ``--vcf``, ``--assembly`` (GRCh37|GRCh38), optional ``--ped``,
``--output-directory``, ``--output-format`` (HTML, JSON, PARQUET, TSV_GENE, TSV_VARIANT, VCF); data versions
via ``-Dexomiser.<hg19|hg38>.data-version`` and ``-Dexomiser.phenotype.data-version``. Requires Java 21+.
Gene results are read from the TSV_GENE output by column name.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import signal
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

ASSEMBLY = {"GRCh38": "hg38", "GRCh37": "hg19"}
_HPO = re.compile(r"^HP:\d{7}$")
_DATA_VERSION = re.compile(r"^\d{4}$")


class ExomiserError(RuntimeError):
    def __init__(self, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


@dataclass(frozen=True)
class ExomiserGeneResult:
    gene_symbol: str
    rank: int
    combined_score: float | None
    phenotype_score: float | None
    variant_score: float | None
    mode_of_inheritance: str | None
    raw: dict

    def as_dict(self) -> dict:
        return {
            "gene_symbol": self.gene_symbol, "rank": self.rank, "combined_score": self.combined_score,
            "phenotype_score": self.phenotype_score, "variant_score": self.variant_score,
            "mode_of_inheritance": self.mode_of_inheritance,
        }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_phenopacket(*, sample_id: str, present: Iterable[str], excluded: Iterable[str] = ()) -> dict:
    """GA4GH Phenopacket v2 subject + phenotypic features, as accepted by Exomiser ``--sample``."""
    present, excluded = sorted(set(present)), sorted(set(excluded))
    bad = [t for t in [*present, *excluded] if not _HPO.match(t)]
    if bad:
        raise ExomiserError(f"Invalid HPO identifiers: {', '.join(bad[:5])}")
    if not present:
        raise ExomiserError("Phenotype prioritization requires at least one observed HPO term")
    return {
        "id": f"siraloom-{sample_id}",
        "subject": {"id": sample_id},
        "phenotypicFeatures": [
            *({"type": {"id": term}} for term in present),
            *({"type": {"id": term}, "excluded": True} for term in excluded),
        ],
        "metaData": {"phenopacketSchemaVersion": "2.0", "createdBy": "SIRALOOM"},
    }


def _number(value: Any) -> float | None:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None


def parse_gene_results(lines: Iterable[str]) -> list[ExomiserGeneResult]:
    """Parse Exomiser JSON/JSONL gene results, keeping the best-scoring entry per gene.

    Exomiser emits one JSON object per gene (per mode of inheritance) with
    ``geneSymbol`` and ``combinedScore``/``priorityScore``/``variantScore``.
    """
    best: dict[str, ExomiserGeneResult] = {}
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except ValueError as exc:
            raise ExomiserError("Exomiser results are not valid JSON lines") from exc
        records = record if isinstance(record, list) else [record]
        for item in records:
            symbol = item.get("geneSymbol") or (item.get("geneIdentifier") or {}).get("geneSymbol")
            if not symbol:
                continue
            result = ExomiserGeneResult(
                gene_symbol=str(symbol).upper(), rank=0,
                combined_score=_number(item.get("combinedScore")),
                phenotype_score=_number(item.get("priorityScore", item.get("phenotypeScore"))),
                variant_score=_number(item.get("variantScore")),
                mode_of_inheritance=item.get("modeOfInheritance"),
                raw={k: item.get(k) for k in ("geneSymbol", "combinedScore", "priorityScore", "variantScore", "modeOfInheritance", "pValue")},
            )
            current = best.get(result.gene_symbol)
            if current is None or (result.combined_score or 0) > (current.combined_score or 0):
                best[result.gene_symbol] = result
    ranked = sorted(best.values(), key=lambda r: -(r.combined_score or 0))
    return [ExomiserGeneResult(**{**r.__dict__, "rank": i + 1}) for i, r in enumerate(ranked)]


def _own_order(result: ExomiserGeneResult) -> tuple[float, float]:
    """Exomiser's RANK column decides; the combined score only where a file has no rank. One gene has a row for each way of inheritance."""
    rank = _number(result.raw.get("RANK"))
    return (rank if rank is not None else float("inf"), -(result.combined_score or 0))


def parse_gene_tsv(lines: Iterable[str]) -> list[ExomiserGeneResult]:
    """Parse Exomiser's TSV_GENE output by header name, keeping the best-scoring row per gene.

    Exomiser writes one row per gene and mode of inheritance with ``GENE_SYMBOL``, ``MOI`` and the
    ``EXOMISER_GENE_COMBINED_SCORE`` / ``EXOMISER_GENE_PHENO_SCORE`` / ``EXOMISER_GENE_VARIANT_SCORE`` columns.
    """
    header: list[str] | None = None
    best: dict[str, ExomiserGeneResult] = {}
    for line in lines:
        if not line.strip():
            continue
        fields = line.rstrip("\n").split("\t")
        if header is None:
            header = [f.lstrip("#").strip().upper() for f in fields]
            missing = {"GENE_SYMBOL", "EXOMISER_GENE_COMBINED_SCORE"} - set(header)
            if missing:
                raise ExomiserError(f"Exomiser TSV_GENE output lacks {sorted(missing)}")
            continue
        row = dict(zip(header, fields))
        symbol = (row.get("GENE_SYMBOL") or "").strip().upper()
        if not symbol or symbol == ".":
            continue
        result = ExomiserGeneResult(
            gene_symbol=symbol, rank=0, combined_score=_number(row.get("EXOMISER_GENE_COMBINED_SCORE")),
            phenotype_score=_number(row.get("EXOMISER_GENE_PHENO_SCORE")),
            variant_score=_number(row.get("EXOMISER_GENE_VARIANT_SCORE")),
            mode_of_inheritance=row.get("MOI") or None,
            raw={k: row.get(k) for k in ("RANK", "GENE_SYMBOL", "MOI", "P-VALUE", "EXOMISER_GENE_COMBINED_SCORE",
                                         "EXOMISER_GENE_PHENO_SCORE", "EXOMISER_GENE_VARIANT_SCORE")},
        )
        current = best.get(symbol)
        if current is None or _own_order(result) < _own_order(current):
            best[symbol] = result
    if header is None:
        raise ExomiserError("Exomiser TSV_GENE output is empty")
    ranked = sorted(best.values(), key=_own_order)
    return [ExomiserGeneResult(**{**r.__dict__, "rank": i + 1}) for i, r in enumerate(ranked)]


class ExomiserRunner:
    """Executes the governed Exomiser CLI. All paths and versions come from the resource contract."""

    def __init__(self, toolchain: dict):
        self.java = str(toolchain.get("java_binary") or "")
        self.jar = str(toolchain.get("jar") or "")
        self.jar_sha256 = str(toolchain.get("jar_sha256") or "").lower()
        self.data_directory = str(toolchain.get("data_directory") or "")
        self.exomiser_version = str(toolchain.get("exomiser_version") or "")
        self.genome_data_version = str(toolchain.get("genome_data_version") or "")
        self.phenotype_data_version = str(toolchain.get("phenotype_data_version") or "")
        self.max_heap = str(toolchain.get("max_heap") or "6g")
        # Which gene-phenotype knowledge Exomiser compares with the patient. ALL_SPECIES (human, mouse, fish and
        # protein-interaction data) is the publisher's default preset. In our 100 published patients it put the
        # disease gene in the first 10 for 75 patients, HUMAN_ONLY for 67; HUMAN_ONLY had more first places (58 to 53),
        # and every gene it lost there stayed in the first four (docs/validation/LAB_RUN_2026-12-17.md, section 11).
        # HUMAN_ONLY ranked best in 386 solved Undiagnosed Diseases Network cases (Cooperstein et al., Genome Med
        # 2025; 17:127), so the laboratory can choose it in Settings; each result names the setting that was used.
        self.phenotype_evidence = str(toolchain.get("phenotype_evidence") or "ALL_SPECIES").upper()
        if self.phenotype_evidence not in {"HUMAN_ONLY", "ALL_SPECIES"}:
            raise ExomiserError("Exomiser contract phenotype_evidence must be HUMAN_ONLY or ALL_SPECIES")
        for name, value in (("java_binary", self.java), ("jar", self.jar), ("data_directory", self.data_directory)):
            if not value or not Path(value).is_absolute():
                raise ExomiserError(f"Exomiser contract must declare an absolute {name}")
        if not re.fullmatch(r"[0-9a-f]{64}", self.jar_sha256):
            raise ExomiserError("Exomiser contract must pin jar_sha256")
        for name, value in (("genome_data_version", self.genome_data_version), ("phenotype_data_version", self.phenotype_data_version)):
            if not _DATA_VERSION.match(value):
                raise ExomiserError(f"Exomiser contract must pin {name} (e.g. 2512)")
        if not self.exomiser_version:
            raise ExomiserError("Exomiser contract must declare exomiser_version")
        from backend.app.domain.compatibility import CompatibilityError, check_exomiser_pairing

        for data_release in {self.genome_data_version, self.phenotype_data_version}:
            try:
                check_exomiser_pairing(cli_version=self.exomiser_version, data_release=data_release,
                                       assembly=str(toolchain.get("assembly") or "GRCh38"))
            except CompatibilityError as exc:
                raise ExomiserError(str(exc)) from exc

    def analysis_script(self) -> Path | None:
        """The publisher's own human-only exome script, shipped next to the jar; None (all species) runs the default preset."""
        if self.phenotype_evidence != "HUMAN_ONLY":
            return None
        script = Path(self.jar).parent / "examples" / "preset-exome-analysis-human-only.yml"
        if not script.is_file():
            # The laboratory chose this setting: another one must not run in its place.
            raise ExomiserError("The laboratory chose human data only, but this Exomiser installation has no "
                                f"{script.name}. Install the publisher's complete package, or choose all species in Settings.")
        return script

    def provenance(self, assembly: str) -> dict:
        script = self.analysis_script()
        return {
            "tool": "Exomiser", "exomiser_version": self.exomiser_version, "jar_sha256": self.jar_sha256,
            "assembly": ASSEMBLY.get(assembly), "genome_data_version": self.genome_data_version,
            "phenotype_data_version": self.phenotype_data_version,
            "phenotype_evidence": "HUMAN_ONLY" if script else "ALL_SPECIES",
            "analysis_script": script.name if script else "exome (default preset)",
            "analysis_script_sha256": _sha256(script) if script else None,
        }

    def command(self, *, phenopacket: Path, vcf: Path, assembly: str, output_dir: Path, ped: Path | None) -> list[str]:
        exo_assembly = ASSEMBLY.get(assembly)
        if exo_assembly is None:
            raise ExomiserError(f"Unsupported assembly for Exomiser: {assembly}")
        cmd = [
            self.java, f"-Xmx{self.max_heap}",
            f"-Dexomiser.data-directory={self.data_directory}",
            f"-Dexomiser.{exo_assembly}.data-version={self.genome_data_version}",
            f"-Dexomiser.phenotype.data-version={self.phenotype_data_version}",
            "-jar", self.jar, "analyse",
            "--sample", str(phenopacket), "--vcf", str(vcf), "--assembly", assembly,
            "--output-directory", str(output_dir), "--output-filename", "siraloom", "--output-format", "TSV_GENE",
        ]
        script = self.analysis_script()
        if script is not None:
            cmd += ["--analysis", str(script)]
        if ped is not None:
            cmd += ["--ped", str(ped)]
        return cmd

    def run(self, *, vcf: Path, assembly: str, sample_id: str, present: list[str], excluded: list[str],
            ped: Path | None = None, timeout_seconds: int = 3600) -> tuple[list[ExomiserGeneResult], dict]:
        if _sha256(Path(self.jar)) != self.jar_sha256:
            raise ExomiserError("Exomiser jar SHA-256 does not match the governed contract")
        with tempfile.TemporaryDirectory(prefix="siraloom-exomiser-") as tmp:
            phenopacket = Path(tmp) / "sample.json"
            phenopacket.write_text(json.dumps(build_phenopacket(sample_id=sample_id, present=present, excluded=excluded)))
            out = Path(tmp) / "results"
            cmd = self.command(phenopacket=phenopacket, vcf=vcf, assembly=assembly, output_dir=out, ped=ped)
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
            try:
                stdout, stderr = proc.communicate(timeout=timeout_seconds)
            except subprocess.TimeoutExpired as exc:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
                raise ExomiserError("Exomiser timed out", retryable=True) from exc
            if proc.returncode != 0:
                raise ExomiserError(f"Exomiser failed (exit {proc.returncode}): {(stderr or stdout)[-2000:]}")
            files = sorted(out.glob("*genes*.tsv"))
            if not files:
                raise ExomiserError("Exomiser produced no TSV_GENE results")
            text = files[0].read_text(encoding="utf-8")
            results = parse_gene_tsv(text.splitlines())
            provenance = {**self.provenance(assembly), "results_sha256": hashlib.sha256(text.encode()).hexdigest(),
                          "command": [c if c != str(vcf) else "$VCF" for c in cmd[1:]]}
            return results, provenance
