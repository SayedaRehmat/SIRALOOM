"""Tool ↔ data release compatibility catalog (configs/compatibility/catalog.v1.json).

A laboratory may hold an older VEP cache or Exomiser data release. SIRALOOM only
qualifies pairings that are documented to work together; anything else is blocked
with an explicit reason instead of silently running a mismatched combination.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

CATALOG_PATH = Path(__file__).resolve().parents[3] / "configs" / "compatibility" / "catalog.v1.json"


class CompatibilityError(ValueError):
    pass


@lru_cache(maxsize=1)
def catalog() -> dict:
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def vep_runtime_for_cache(cache_version: int | str, assembly: str) -> dict:
    """The VEP runtime entry that matches a cache release (Ensembl: cache release == VEP release)."""
    release = int(str(cache_version).split(".")[0])
    for entry in catalog()["vep"]:
        if release in entry["cache_versions"]:
            if assembly not in entry["assemblies"]:
                raise CompatibilityError(f"VEP {entry['package_version']} does not support assembly {assembly}")
            return entry
    supported = ", ".join(str(e["release"]) for e in catalog()["vep"])
    raise CompatibilityError(f"VEP cache release {release} is not supported; supported releases: {supported}")


def check_vep_pairing(*, runtime_version: str, cache_version: int | str, assembly: str) -> dict:
    entry = vep_runtime_for_cache(cache_version, assembly)
    reported = str(runtime_version).strip()
    if reported not in {entry["package_version"], entry["reported_version"]} and reported.split(".")[0] != str(entry["release"]):
        raise CompatibilityError(
            f"VEP runtime {reported} cannot use cache release {cache_version}; it requires the VEP {entry['release']} worker "
            f"({entry['lock']})"
        )
    return entry


def check_exomiser_pairing(*, cli_version: str, data_release: str, assembly: str) -> dict:
    for entry in catalog()["exomiser"]:
        if entry["data_release"] == str(data_release):
            if cli_version not in entry["cli_versions"]:
                raise CompatibilityError(
                    f"Exomiser data {data_release} is documented for CLI {', '.join(entry['cli_versions'])}, not {cli_version}"
                )
            if assembly not in entry["assemblies"]:
                raise CompatibilityError(f"Exomiser data {data_release} has no {assembly} release")
            return entry
    raise CompatibilityError(f"Exomiser data release {data_release} is not in the compatibility catalog")


def check_gnomad_fields(*, release: str, dataset: str, header_info_ids: set[str]) -> dict:
    for entry in catalog()["gnomad"]:
        if entry["release"] == release and entry["dataset"] == dataset:
            missing = [f for f in entry["required_fields"] if f not in header_info_ids]
            if missing:
                raise CompatibilityError(f"gnomAD {release} {dataset} file lacks required fields: {', '.join(missing)}")
            return entry
    raise CompatibilityError(f"gnomAD {release} {dataset} is not in the compatibility catalog")
