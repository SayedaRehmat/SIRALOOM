from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import sqlite3
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

from backend.app.domain.resource_execution import ResolvedResourceExecution


class ClinVarProviderError(RuntimeError):
    """Raised when a governed ClinVar release cannot be queried safely."""


@dataclass(frozen=True)
class ClinVarAssertion:
    record_type: str
    accession: str
    version: str | None
    variation_id: str | None
    rcv_accessions: tuple[str, ...]
    genome_build: str
    chromosome: str
    position: int
    reference: str
    alternate: str
    classification: str | None
    review_status: str | None
    condition: str | None
    submitter: str | None
    assertion_method: str | None
    record_sha256: str
    payload: dict[str, Any]


class ClinVarVCVProvider:
    """Query a pinned NCBI ClinVar VCV XML release through a local derived index.

    The XML release is the authoritative resource. SQLite is only a deterministic
    query acceleration layer and is rebuilt whenever the source checksum changes.
    The adapter never queries a rolling/current ClinVar API.
    """

    provider_id = "NCBI ClinVar"
    provider_version = "release-xml-v1"
    dataset = "ClinVar VCV XML"

    def __init__(
        self,
        *,
        xml_path: str,
        resource_id: UUID,
        resource_version: str,
        qualification_id: UUID,
        qualification_version: str,
        contract_hash: str,
        genome_build: str,
        index_root: str,
    ) -> None:
        self.xml_path = Path(xml_path)
        self.resource_id = resource_id
        self.resource_version = resource_version
        self.qualification_id = qualification_id
        self.qualification_version = qualification_version
        self.contract_hash = contract_hash
        self.genome_build = genome_build
        self.index_path = clinvar_index_path(index_root, resource_id, resource_version, genome_build)
        self._validate_inputs()
        self.source_sha256 = _sha256_file(self.xml_path)
        self._source_identity = _file_identity(self.xml_path)
        self._index_verified_for: tuple[int, int, int] | None = None

    @classmethod
    def from_execution_contract(
        cls,
        *,
        resolved: ResolvedResourceExecution,
        resource_location: str | None,
        genome_build: str,
        index_root: str,
    ) -> "ClinVarVCVProvider":
        contract = resolved.contract
        cls.validate_contract(contract, resource_location=resource_location)
        return cls(
            xml_path=contract.location,
            resource_id=resolved.resource_id,
            resource_version=resolved.resource_version,
            qualification_id=resolved.qualification_id,
            qualification_version=resolved.qualification_version,
            contract_hash=resolved.contract_hash,
            genome_build=genome_build,
            index_root=index_root,
        )

    @classmethod
    def validate_contract(cls, contract, *, resource_location: str | None) -> None:
        """Contract checks only (no file access): shared by the adapter and analysis preflight."""
        if contract.provider_id != cls.provider_id:
            raise ClinVarProviderError(
                f"ClinVar provider mismatch: {contract.provider_id!r}"
            )
        if contract.provider_version != cls.provider_version:
            raise ClinVarProviderError(
                f"ClinVar provider version mismatch: {contract.provider_version!r}"
            )
        if str(contract.access_method).upper() not in {"LOCAL", "FILE", "LOCAL_ONLY"}:
            raise ClinVarProviderError(
                "ClinVar VCV execution must use the staged local XML file."
            )
        if not contract.location:
            raise ClinVarProviderError("ClinVar execution contract has no local artifact location.")
        if resource_location is None or os.path.abspath(resource_location) != os.path.abspath(contract.location):
            raise ClinVarProviderError(
                "ClinVar execution location does not match the registered resource location."
            )

    def query_variant(
        self,
        *,
        chromosome: str,
        position: int,
        reference: str,
        alternate: str,
    ) -> list[ClinVarAssertion]:
        self._ensure_index()
        key = _variant_key(self.genome_build, chromosome, position, reference, alternate)
        with closing(sqlite3.connect(self.index_path)) as connection:
            rows = connection.execute(
                """
                SELECT record_type, accession, version, variation_id, rcv_accessions,
                       genome_build, chromosome, position, reference, alternate,
                       classification, review_status, condition, submitter,
                       assertion_method, record_sha256, payload_json
                FROM clinvar_records
                WHERE variant_key = ?
                ORDER BY record_type, accession, COALESCE(version, '')
                """,
                (key,),
            ).fetchall()
            combined = {accession for accession in {row[1] for row in rows if row[0] == "VCV"}
                        if _describes_a_combination(connection, accession)}
        found = [_row_to_assertion(row) for row in rows]
        for assertion in found:
            vcv = (assertion.payload.get("vcv") or {}).get("accession") or assertion.accession
            if vcv in combined:
                assertion.payload["combination"] = True
        return found

    def known_disease_keys(self) -> list[str]:
        """SIRALOOM keys of every variant this release lists as pathogenic or likely pathogenic.

        ClinVar's own aggregate (VCV) with assertion criteria; conflicting and unreviewed ones are left out.
        """
        self._ensure_index()
        return _known_disease_keys(self.index_path)

    def query_residue(self, *, transcript: str, protein_position: int) -> list[dict[str, Any]]:
        """ClinVar missense variants at one amino acid of a RefSeq transcript (NM_, unversioned)."""
        self._ensure_index()
        accession = str(transcript or "").split(".", 1)[0]
        with closing(sqlite3.connect(self.index_path)) as connection:
            rows = connection.execute(
                """
                SELECT transcript, protein_position, reference_aa, alternate_aa, protein_change, variant_key,
                       accession, version, classification, review_status
                FROM clinvar_missense WHERE transcript = ? AND protein_position = ?
                ORDER BY variant_key, accession
                """,
                (accession, int(protein_position)),
            ).fetchall()
            # Such a record names the changes of all its variants, and its class belongs to none of them alone.
            combined = {row[6] for row in rows if _describes_a_combination(connection, row[6])}
            rows = [row for row in rows if row[6] not in combined]
        keys = ("transcript", "protein_position", "reference_aa", "alternate_aa", "protein_change", "variant_key",
                "accession", "version", "classification", "review_status")
        return [dict(zip(keys, row)) for row in rows]

    def query_gene(self, *, transcript: str, protein_position: int | None, near: int) -> dict[str, Any]:
        """How many clearly classified variants ClinVar lists in a gene, and how many missense ones near a position.

        ``gene`` is None when the index was made before these counts existed; the next ClinVar release brings them.
        """
        self._ensure_index()
        accession = str(transcript or "").split(".", 1)[0]
        with closing(sqlite3.connect(self.index_path)) as connection:
            counts = None
            if connection.execute("SELECT 1 FROM sqlite_master WHERE name = 'clinvar_gene_counts'").fetchone():
                counts = {name: 0 for name in GENE_COUNTS}
                counts.update(connection.execute("SELECT kind, variants FROM clinvar_gene_counts WHERE transcript = ?", (accession,)).fetchall())
            around = None
            if protein_position is not None and connection.execute("SELECT 1 FROM sqlite_master WHERE name = 'clinvar_clear_missense'").fetchone():
                around = {name: 0 for name in ("pathogenic", "benign")}
                around.update(connection.execute(
                    "SELECT side, COUNT(DISTINCT variant_key) FROM clinvar_clear_missense "
                    "WHERE transcript = ? AND protein_position BETWEEN ? AND ? AND protein_position <> ? GROUP BY side",
                    (accession, protein_position - near, protein_position + near, protein_position)).fetchall())
            elif protein_position is not None:      # an index from before this table: the same answer, more slowly
                rows = connection.execute(
                    "SELECT DISTINCT variant_key, accession, classification, review_status FROM clinvar_missense "
                    "WHERE transcript = ? AND protein_position BETWEEN ? AND ? AND protein_position <> ?",
                    (accession, protein_position - near, protein_position + near, protein_position)).fetchall()
                sides = {(key, side) for key, vcv, result, status in rows if (side := _clear_side(result, status))
                         and not _describes_a_combination(connection, vcv)}
                around = {name: sum(1 for _, side in sides if side == name) for name in ("pathogenic", "benign")}
            last = connection.execute("SELECT MAX(protein_position) FROM clinvar_missense WHERE transcript = ?", (accession,)).fetchone()[0] if around else None
        return {"gene": counts, "near": around, "last_position": last}

    def execution_metadata(self) -> dict[str, Any]:
        index_sha256 = _sha256_file(self.index_path) if self.index_path.exists() else None
        return {
            "authoritative_artifact": str(self.xml_path),
            "authoritative_artifact_sha256": self.source_sha256,
            "derived_index": str(self.index_path),
            "derived_index_sha256": index_sha256,
            "index_schema_version": CLINVAR_INDEX_SCHEMA_VERSION,
            "resource_id": str(self.resource_id),
            "resource_version": self.resource_version,
            "qualification_id": str(self.qualification_id),
            "qualification_version": self.qualification_version,
            "contract_hash": self.contract_hash,
        }

    def _validate_inputs(self) -> None:
        if not self.xml_path.is_file():
            raise ClinVarProviderError(f"ClinVar XML artifact does not exist: {self.xml_path}")
        if not self.xml_path.name.startswith("ClinVarVCVRelease_") or not self.xml_path.name.endswith(".xml.gz"):
            raise ClinVarProviderError(
                f"Unexpected ClinVar VCV artifact filename: {self.xml_path.name}"
            )
        if self.genome_build not in {"GRCh37", "GRCh38"}:
            raise ClinVarProviderError(f"Unsupported ClinVar genome build: {self.genome_build}")

    def _ensure_index(self) -> None:
        # A long-lived provider must not trust a checksum captured earlier if the release file
        # was replaced. Re-hash the authoritative artifact only when its file identity (inode,
        # size, modification time) has changed: hashing the 6 GB release on every variant query
        # made a single exome's evidence step take hours (live lab finding).
        identity = _file_identity(self.xml_path)
        if identity != self._source_identity:
            self.source_sha256 = _sha256_file(self.xml_path)
            self._source_identity = identity
            self._index_verified_for = None
        if self._index_verified_for == identity:
            return
        source_sha256 = self.source_sha256
        if _index_is_current(self.index_path, source_sha256, self.resource_version, self.genome_build):
            self._index_verified_for = identity
            return
        _build_index(
            xml_path=self.xml_path,
            index_path=self.index_path,
            source_sha256=source_sha256,
            resource_version=self.resource_version,
            genome_build=self.genome_build,
        )
        self._index_verified_for = identity


def _known_disease_keys(index_path: Path) -> list[str]:
    with closing(sqlite3.connect(index_path)) as connection:
        rows = connection.execute(
            """
            SELECT DISTINCT variant_key FROM clinvar_records
            WHERE record_type = 'VCV'
              AND (classification LIKE 'Pathogenic%' OR classification LIKE 'Likely pathogenic%')
              AND (review_status LIKE 'criteria provided%' OR review_status LIKE 'reviewed by expert panel%'
                   OR review_status LIKE 'practice guideline%')
              AND review_status NOT LIKE '%conflicting%'
            """
        ).fetchall()
    return [str(key).replace("|", ":") for (key,) in rows]


def disease_keys_of_release(index_path: Path) -> list[str] | None:
    """The same from a finished index, without building one. None when there is none in this version's format."""
    if not index_path.is_file():
        return None
    try:
        with closing(sqlite3.connect(index_path)) as connection:
            version = connection.execute("SELECT value FROM metadata WHERE key = 'schema_version'").fetchone()
        return _known_disease_keys(index_path) if version and version[0] == CLINVAR_INDEX_SCHEMA_VERSION else None
    except sqlite3.Error:
        return None


def _describes_a_combination(connection: sqlite3.Connection, accession: str) -> bool:
    """Whether a ClinVar record is about several variants together (haplotype, genotype), not about one variant.

    The class then belongs to the combination only: ClinVar calls CFTR TG[13] together with T[5] pathogenic and TG[13]
    alone benign. The index holds one row for each variant of such a record. A variant of the pseudoautosomal region is
    listed on X and on Y and is still one variant.
    """
    alleles = connection.execute(
        "SELECT DISTINCT chromosome, position, reference, alternate FROM clinvar_records "
        "WHERE record_type = 'VCV' AND accession = ? LIMIT 20", (accession,)).fetchall()
    on_x_and_y = len(alleles) == 2 and {a[0] for a in alleles} == {"X", "Y"} and alleles[0][2:] == alleles[1][2:]
    return len(alleles) > 1 and not on_x_and_y


def _file_identity(path: Path) -> tuple[int, int, int]:
    status = path.stat()
    return (status.st_ino, status.st_size, status.st_mtime_ns)


# Version 2: insertions and duplications indexed from their VCF-style location attributes.
# 3: record digests are SHA-256 of the indexed record content (previously of the re-serialised
#    XML, which dominated build time); indexes are built after the bulk load.
CLINVAR_INDEX_SCHEMA_VERSION = "4"
LOCATION_KEYS = ("Assembly", "Chr", "start", "stop", "referenceAllele", "alternateAllele",
                 "positionVCF", "referenceAlleleVCF", "alternateAlleleVCF")


def clinvar_index_path(index_root: str, resource_id: UUID, resource_version: str, genome_build: str) -> Path:
    return Path(index_root) / "clinvar" / str(resource_id) / resource_version / genome_build / "index.sqlite3"


def build_release_index(
    *,
    xml_path: Path,
    resource_id: UUID,
    resource_version: str,
    genome_build: str,
    index_root: str,
) -> dict[str, Any]:
    """Build (or confirm) the derived query index for a ClinVar release.

    Called at resource qualification so the one-time parse of the release (hours for a full
    monthly XML on a small server) is part of onboarding, not of the first patient analysis.
    """
    index_path = clinvar_index_path(index_root, resource_id, resource_version, genome_build)
    source_sha256 = _sha256_file(xml_path)
    reused = _index_is_current(index_path, source_sha256, resource_version, genome_build)
    if not reused:
        _build_index(
            xml_path=xml_path,
            index_path=index_path,
            source_sha256=source_sha256,
            resource_version=resource_version,
            genome_build=genome_build,
        )
    with closing(sqlite3.connect(index_path)) as connection:
        records = int(connection.execute("SELECT COUNT(*) FROM clinvar_records").fetchone()[0])
        variants = int(connection.execute("SELECT COUNT(DISTINCT variant_key) FROM clinvar_records").fetchone()[0])
        elements = connection.execute("SELECT value FROM metadata WHERE key = 'xml_elements'").fetchone()
    return {
        "index_path": str(index_path),
        "index_schema_version": CLINVAR_INDEX_SCHEMA_VERSION,
        "source_sha256": source_sha256,
        "index_sha256": _sha256_file(index_path),
        "genome_build": genome_build,
        "records": records,
        "distinct_variants": variants,
        "xml_elements": int(elements[0]) if elements else None,
        "reused_existing_index": reused,
    }


def _variant_key(
    genome_build: str,
    chromosome: str,
    position: int,
    reference: str,
    alternate: str,
) -> str:
    return "|".join(
        (
            genome_build,
            chromosome.removeprefix("chr"),
            str(position),
            reference.upper(),
            alternate.upper(),
        )
    )


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _build_index(
    *,
    xml_path: Path,
    index_path: Path,
    source_sha256: str,
    resource_version: str,
    genome_build: str,
) -> None:
    """Build under an exclusive file lock; a process that waited finds the index already built and stops.

    The scheduled index task and an analysis's evidence step can both find the index outdated after an upgrade;
    without the lock they built the same 12 GB index twice at once.
    """
    import fcntl

    index_path.parent.mkdir(parents=True, exist_ok=True)
    with open(index_path.parent / ".build.lock", "w") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        try:
            if _index_is_current(index_path, source_sha256, resource_version, genome_build):
                return
            for left_over in index_path.parent.glob(f".{index_path.name}.*.tmp"):   # of a builder that was stopped; the lock is ours
                left_over.unlink(missing_ok=True)
            _build_index_unlocked(xml_path=xml_path, index_path=index_path, source_sha256=source_sha256,
                                  resource_version=resource_version, genome_build=genome_build)
        finally:
            fcntl.flock(lock_file, fcntl.LOCK_UN)


def _index_is_current(
    index_path: Path,
    source_sha256: str,
    resource_version: str,
    genome_build: str,
) -> bool:
    if not index_path.is_file():
        return False
    try:
        with closing(sqlite3.connect(index_path)) as connection:
            rows = dict(connection.execute("SELECT key, value FROM metadata").fetchall())
        return (
            rows.get("schema_version") == CLINVAR_INDEX_SCHEMA_VERSION
            and rows.get("source_sha256") == source_sha256
            and rows.get("resource_version") == resource_version
            and rows.get("genome_build") == genome_build
        )
    except (sqlite3.Error, OSError):
        return False


def _build_index_unlocked(
    *,
    xml_path: Path,
    index_path: Path,
    source_sha256: str,
    resource_version: str,
    genome_build: str,
) -> None:
    index_path.parent.mkdir(parents=True, exist_ok=True)
    # An index from an older format or release is never read again (it is not current), and a full ClinVar
    # index is about 12 GB: removing it before the rebuild avoids needing twice that space (a local rebuild
    # after the format change filled the disk). Pieces of a stopped build are removed by _build_index.
    try:
        index_path.unlink()
    except FileNotFoundError:
        pass
    with tempfile.NamedTemporaryFile(
        prefix=f".{index_path.name}.",
        suffix=".tmp",
        dir=index_path.parent,
        delete=False,
    ) as temporary:
        temporary_path = Path(temporary.name)

    try:
        with closing(sqlite3.connect(temporary_path)) as connection:
            # The index is written to a temporary file and atomically replaced only after a
            # complete build, so the build itself needs no journal; the finished file is
            # flushed to disk before the replace.
            connection.execute("PRAGMA journal_mode=OFF")
            connection.execute("PRAGMA synchronous=OFF")
            connection.execute("PRAGMA temp_store=MEMORY")
            connection.execute("PRAGMA cache_size=-262144")
            connection.executescript(
                """
                CREATE TABLE metadata (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE clinvar_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    variant_key TEXT NOT NULL,
                    record_type TEXT NOT NULL,
                    accession TEXT NOT NULL,
                    version TEXT,
                    variation_id TEXT,
                    rcv_accessions TEXT NOT NULL,
                    genome_build TEXT NOT NULL,
                    chromosome TEXT NOT NULL,
                    position INTEGER NOT NULL,
                    reference TEXT NOT NULL,
                    alternate TEXT NOT NULL,
                    classification TEXT,
                    review_status TEXT,
                    condition TEXT,
                    submitter TEXT,
                    assertion_method TEXT,
                    record_sha256 TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );

                CREATE TABLE clinvar_gene_counts (
                    transcript TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    variants INTEGER NOT NULL,
                    PRIMARY KEY (transcript, kind)
                );

                -- Clearly classified single variants, stored in the order of the question "what lies near this position?".
                CREATE TABLE clinvar_clear_missense (
                    transcript TEXT NOT NULL,
                    protein_position INTEGER NOT NULL,
                    side TEXT NOT NULL,
                    variant_key TEXT NOT NULL,
                    PRIMARY KEY (transcript, protein_position, side, variant_key)
                ) WITHOUT ROWID;

                CREATE TABLE clinvar_missense (
                    transcript TEXT NOT NULL,
                    protein_position INTEGER NOT NULL,
                    reference_aa TEXT NOT NULL,
                    alternate_aa TEXT NOT NULL,
                    protein_change TEXT NOT NULL,
                    variant_key TEXT NOT NULL,
                    accession TEXT NOT NULL,
                    version TEXT,
                    classification TEXT,
                    review_status TEXT
                );

                """
            )
            connection.executemany(
                "INSERT INTO metadata(key, value) VALUES (?, ?)",
                (
                    ("schema_version", CLINVAR_INDEX_SCHEMA_VERSION),
                    ("source_sha256", source_sha256),
                    ("resource_version", resource_version),
                    ("genome_build", genome_build),
                ),
            )

            insert = """
                INSERT INTO clinvar_records (
                    variant_key, record_type, accession, version,
                    variation_id, rcv_accessions, genome_build,
                    chromosome, position, reference, alternate,
                    classification, review_status, condition,
                    submitter, assertion_method, record_sha256,
                    payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """
            insert_missense = "INSERT INTO clinvar_missense VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            insert_clear = "INSERT OR IGNORE INTO clinvar_clear_missense VALUES (?, ?, ?, ?)"
            batch: list[tuple[Any, ...]] = []
            missense: list[tuple[Any, ...]] = []
            elements = 0
            genes: Counter = Counter()
            clear: list[tuple[str, int, str, str]] = []
            for rows, missense_rows, clear_rows, gene_counts, count in _parsed_release(xml_path, genome_build):
                elements += count
                batch.extend(rows)
                missense.extend(missense_rows)
                genes.update(gene_counts)
                clear.extend(clear_rows)
                if len(clear) >= 200_000:
                    connection.executemany(insert_clear, sorted(clear))
                    clear.clear()
                if len(batch) >= 5000:
                    connection.executemany(insert, batch)
                    connection.executemany(insert_missense, missense)
                    batch.clear()
                    missense.clear()
            connection.execute("INSERT INTO metadata(key, value) VALUES ('xml_elements', ?)", (str(elements),))
            if batch:
                connection.executemany(insert, batch)
            if missense:
                connection.executemany(insert_missense, missense)
            connection.executemany(insert_clear, sorted(clear))
            connection.executemany("INSERT INTO clinvar_gene_counts VALUES (?, ?, ?)", [(*key, n) for key, n in sorted(genes.items())])
            connection.execute("CREATE INDEX idx_clinvar_missense ON clinvar_missense(transcript, protein_position)")
            connection.execute("CREATE INDEX idx_clinvar_variant_key ON clinvar_records(variant_key)")
            connection.execute("CREATE INDEX idx_clinvar_accession ON clinvar_records(record_type, accession, version)")
            connection.commit()
        with open(temporary_path, "rb+") as built:
            os.fsync(built.fileno())
        os.replace(temporary_path, index_path)
    except Exception as exc:
        temporary_path.unlink(missing_ok=True)
        raise ClinVarProviderError(f"Failed to build ClinVar derived index: {exc}") from exc


_ARCHIVE_START, _ARCHIVE_END = b"<VariationArchive", b"</VariationArchive>"
_BATCH_BYTES = 16 * 1024 * 1024
_ALONE_BELOW_BYTES = 32 * 1024 * 1024


def _wrapper(head: bytes) -> tuple[bytes, bytes]:
    """The release's own opening (declaration, root element with its namespaces) and closing, to put around a batch."""
    root = re.search(rb"<([A-Za-z_][^\s/>]*)[^>]*>", head)
    if root is None:
        raise ET.ParseError("no root element")
    return head[:root.end()], b"</" + root.group(1) + b">"


def _archive_batches(handle, size: int = _BATCH_BYTES):
    """Cut the decompressed release into pieces that hold whole records; the last piece is everything around them.

    Every byte is in exactly one piece and every piece is read as XML, so damage anywhere is still found.
    """
    skeleton, rest, opening, closing_tag = b"", b"", None, b""
    while data := handle.read(size):
        rest += data
        if opening is None:
            first = rest.find(_ARCHIVE_START)
            if first < 0:
                continue
            opening, closing_tag = _wrapper(rest[:first])
            skeleton, rest = rest[:first], rest[first:]
        last = rest.rfind(_ARCHIVE_END)
        if last >= 0:
            last += len(_ARCHIVE_END)
            yield opening + rest[:last] + closing_tag
            rest = rest[last:]
    yield skeleton + rest


def parse_archives(_shared: Any, data: bytes, genome_build: str) -> tuple[list, list, list, Counter, int]:
    """Rows of one piece of the release (runs in a helper process)."""
    root = ET.fromstring(data)
    rows, missense, clear, genes = [], [], [], Counter()
    for element in root.iter():
        if _local_name(element.tag) == "VariationArchive":
            found = _rows_from_variation_archive(element, genome_build)
            rows.extend(found)
            if found:
                missense.extend(_missense_rows(element, found[0]))
                if len({row[0] for row in found}) == 1 or {row[7] for row in found} == {"X", "Y"}:   # not a combination of variants
                    genes.update(_gene_counts(element, found[0]))
                    side = _clear_side(found[0][11], found[0][12])
                    clear.extend((row[0], row[1], side, row[5]) for row in (_missense_rows(element, found[0]) if side else ()))
    return rows, missense, clear, genes, sum(1 for _ in root.iter())


def _parsed_release(xml_path: Path, genome_build: str):
    """Every piece's rows in the order of the file. A full release is read by several processes at the same time."""
    with gzip.open(xml_path, "rb") as handle:
        if xml_path.stat().st_size < _ALONE_BELOW_BYTES:
            for piece in _archive_batches(handle):
                yield parse_archives(None, piece, genome_build)
            return
        from collections import deque

        from backend.app.infrastructure.helper_pool import HelperPool

        size = min(8, max(1, (os.cpu_count() or 2) - 2))
        pending: deque = deque()
        with HelperPool(size) as pool:
            for piece in _archive_batches(handle):
                pending.append(pool.submit("backend.app.adapters.evidence.clinvar:parse_archives", piece, genome_build))
                if len(pending) > size + 2:
                    yield pending.popleft().result()
            while pending:
                yield pending.popleft().result()


def _rows_from_variation_archive(
    element: ET.Element,
    genome_build: str,
) -> list[tuple[Any, ...]]:
    variation_id = element.attrib.get("VariationID")
    vcv_accession = element.attrib.get("Accession")
    vcv_version = element.attrib.get("Version")
    if not vcv_accession:
        return []

    # One pass over the archive collects locations, assertions and RCV accessions.
    locations, assertions, rcv_nodes = [], [], []
    for node in element.iter():
        name = _local_name(node.tag)
        if name == "SequenceLocation":
            attrib = node.attrib
            if (
                attrib.get("Assembly") == genome_build
                and attrib.get("Chr")
                and (
                    # Insertions and duplications carry only the VCF-style attributes
                    # (positionVCF, referenceAlleleVCF, alternateAlleleVCF); requiring
                    # referenceAllele/alternateAllele dropped every such record from the
                    # index, e.g. the expert-panel MSH6 c.3557-4dup (VCV000089418).
                    all(attrib.get(key) for key in ("positionVCF", "referenceAlleleVCF", "alternateAlleleVCF"))
                    or all(attrib.get(key) for key in ("start", "referenceAllele", "alternateAllele"))
                )
            ):
                locations.append(node)
        elif name == "ClinicalAssertion":
            assertions.append(node)
        elif name in {"RCVAccession", "ClinVarAccession"}:
            rcv_nodes.append(node)
    if not locations:
        return []

    rcv_accessions = _rcv_accessions_from(rcv_nodes)

    aggregate_classification = _text_at(
        element,
        "ClassifiedRecord/Classifications/GermlineClassification/Description",
    )
    aggregate_review_status = _text_at(
        element,
        "ClassifiedRecord/Classifications/GermlineClassification/ReviewStatus",
    )

    rows: list[tuple[Any, ...]] = []
    seen_keys: set[str] = set()
    for location in locations:
        chromosome = str(location.attrib["Chr"])
        position = int(location.attrib.get("positionVCF") or location.attrib["start"])
        reference = str(
            location.attrib.get("referenceAlleleVCF")
            or location.attrib["referenceAllele"]
        )
        alternate = str(
            location.attrib.get("alternateAlleleVCF")
            or location.attrib["alternateAllele"]
        )
        # The same allele can be described by more than one location (for example the
        # record's own location and a submitter's); index each allele once per record.
        location_key = _variant_key(genome_build, chromosome, position, reference, alternate)
        if location_key in seen_keys:
            continue
        seen_keys.add(location_key)
        aggregate_payload = {
            "vcv": {
                "accession": vcv_accession,
                "version": vcv_version,
                "variation_id": variation_id,
            },
            "rcv_accessions": list(rcv_accessions),
            "genome_build": genome_build,
            "location": {key: location.attrib[key] for key in LOCATION_KEYS if key in location.attrib},
            "classification": aggregate_classification,
            "review_status": aggregate_review_status,
            "interpretive_use": "VCV_AGGREGATE_EVIDENCE_REQUIRES_REVIEW",
        }
        aggregate_json = json.dumps(aggregate_payload, sort_keys=True, separators=(",", ":"))
        rows.append(
            (
                _variant_key(genome_build, chromosome, position, reference, alternate),
                "VCV",
                vcv_accession,
                vcv_version,
                variation_id,
                json.dumps(rcv_accessions, separators=(",", ":")),
                genome_build,
                chromosome,
                position,
                reference,
                alternate,
                aggregate_classification,
                aggregate_review_status,
                None,
                None,
                None,
                hashlib.sha256(aggregate_json.encode("utf-8")).hexdigest(),
                aggregate_json,
            )
        )

        for assertion in assertions:
            # Submitted records (SCV) put the class and review status directly under <Classification>
            # (<GermlineClassification>Pathogenic</GermlineClassification>); only the aggregate record wraps them
            # in <Description>. Reading the aggregate's layout here left every submission's class empty.
            classification = (
                _text_at(assertion, "Classification/GermlineClassification")
                or _text_at(assertion, "Classification/GermlineClassification/Description")
            ) if assertion is not None else None
            review_status = (
                _text_at(assertion, "Classification/ReviewStatus")
                or _text_at(assertion, "Classification/GermlineClassification/ReviewStatus")
            ) if assertion is not None else None
            condition = _scv_condition(assertion)
            submitter = _scv_submitter(assertion)
            assertion_method = _attribute_value(
                assertion,
                element_name="Attribute",
                attribute_name="Type",
                attribute_value="AssertionMethod",
            ) if assertion is not None else None
            if assertion is not None:
                accession_node = next(
                    (
                        node for node in assertion.iter()
                        if _local_name(node.tag) == "ClinVarAccession"
                    ),
                    None,
                )
                scv_accession = accession_node.attrib.get("Accession") if accession_node is not None else None
                scv_version = accession_node.attrib.get("Version") if accession_node is not None else None
            else:
                scv_accession = None
                scv_version = None

            payload = {
                "vcv": {
                    "accession": vcv_accession,
                    "version": vcv_version,
                    "variation_id": variation_id,
                },
                "scv": (
                    {
                        "accession": scv_accession,
                        "version": scv_version,
                    }
                    if scv_accession
                    else None
                ),
                "rcv_accessions": list(rcv_accessions),
                "genome_build": genome_build,
                "location": {key: location.attrib[key] for key in LOCATION_KEYS if key in location.attrib},
                "classification": classification,
                "review_status": review_status,
                "condition": condition,
                "submitter": submitter,
                "assertion_method": assertion_method,
            }
            record_type = "SCV" if scv_accession else "VCV"
            accession = scv_accession or vcv_accession
            version = scv_version or vcv_version
            record_json = json.dumps(payload, sort_keys=True, separators=(",", ":"))
            rows.append(
                (
                    _variant_key(genome_build, chromosome, position, reference, alternate),
                    record_type,
                    accession,
                    version,
                    variation_id,
                    json.dumps(rcv_accessions, separators=(",", ":")),
                    genome_build,
                    chromosome,
                    position,
                    reference,
                    alternate,
                    classification,
                    review_status,
                    condition,
                    submitter,
                    assertion_method,
                    hashlib.sha256(record_json.encode("utf-8")).hexdigest(),
                    record_json,
                )
            )
    return rows


_PROTEIN_MISSENSE = re.compile(r"^p\.([A-Z][a-z]{2})(\d+)([A-Z][a-z]{2})$")


_PROTEIN_EARLY_STOP = re.compile(r"^p\.[A-Z][a-z]{2}\d+(?:Ter|[A-Za-z]*fs\S*)$")
GENE_COUNTS = ("missense_pathogenic", "missense_benign", "truncating_pathogenic")


def _clear_side(classification: str | None, review_status: str | None) -> str | None:
    """pathogenic or benign, when at least one submitter gave criteria and nobody disagrees."""
    status, result = str(review_status or "").lower(), str(classification or "").lower()
    if "conflicting" in status or not status.startswith(("criteria provided", "reviewed by expert panel", "practice guideline")):
        return None
    return "pathogenic" if result.startswith(("pathogenic", "likely pathogenic")) else "benign" if result.startswith(("benign", "likely benign")) else None


def _gene_counts(element: ET.Element, aggregate_row: tuple[Any, ...]) -> set[tuple[str, str]]:
    """(transcript, kind) that this record adds one variant to."""
    side = _clear_side(aggregate_row[11], aggregate_row[12]) if aggregate_row[1] == "VCV" else None
    found = set()
    for transcript, protein in _protein_changes(element) if side else ():
        missense = _PROTEIN_MISSENSE.match(protein)
        if missense and missense.group(3) != "Ter" and missense.group(1) != missense.group(3):
            found.add((transcript, f"missense_{side}"))
        elif side == "pathogenic" and _PROTEIN_EARLY_STOP.match(protein):
            found.add((transcript, "truncating_pathogenic"))
    return found


def _protein_changes(element: ET.Element):
    """(NM_ transcript, protein change) of each HGVS pair of a record."""
    for hgvs in element.iter():
        if _local_name(hgvs.tag) != "HGVS":
            continue
        nucleotide = protein = None
        for child in hgvs:
            name = _local_name(child.tag)
            if name == "NucleotideExpression":
                nucleotide = child.attrib.get("sequenceAccession") or ""
            elif name == "ProteinExpression":
                protein = child.attrib.get("change") or ""
        if nucleotide and nucleotide.startswith("NM_") and protein:
            yield nucleotide, protein


def _missense_rows(element: ET.Element, aggregate_row: tuple[Any, ...]) -> list[tuple[Any, ...]]:
    """Missense protein changes of a ClinVar variant, keyed by RefSeq transcript (NM_, unversioned).

    ClinVar lists each HGVS expression as a nucleotide (NM_) and protein (NP_) pair; the residue
    table lets PS1/PM5 find other variants at the same amino acid on the same transcript. The
    aggregate (VCV) classification and review status are recorded with each row.
    """
    variant_key, record_type, accession, version = aggregate_row[0], aggregate_row[1], aggregate_row[2], aggregate_row[3]
    classification, review_status = aggregate_row[11], aggregate_row[12]
    if record_type != "VCV":
        return []
    out, seen = [], set()
    for nucleotide, protein in _protein_changes(element):
        match = _PROTEIN_MISSENSE.match(protein)
        if not match or match.group(3) == "Ter" or match.group(1) == match.group(3):
            continue
        key = (nucleotide, protein)
        if key in seen:
            continue
        seen.add(key)
        out.append((nucleotide, int(match.group(2)), match.group(1), match.group(3), protein, variant_key,
                    accession, version, classification, review_status))
    return out


def _rcv_accessions(element: ET.Element) -> tuple[str, ...]:
    return _rcv_accessions_from(
        node for node in element.iter() if _local_name(node.tag) in {"RCVAccession", "ClinVarAccession"}
    )


def _rcv_accessions_from(nodes) -> tuple[str, ...]:
    values: list[str] = []
    for node in nodes:
        accession = node.attrib.get("Accession") or node.attrib.get("Acc")
        if accession and accession.startswith("RCV"):
            version = node.attrib.get("Version")
            values.append(f"{accession}.{version}" if version else accession)
    return tuple(dict.fromkeys(values))


def _text_at(element: ET.Element | None, path: str) -> str | None:
    if element is None:
        return None
    current: ET.Element | None = element
    for part in path.split("/"):
        if not part:
            continue
        current = next(
            (
                child for child in current
                if _local_name(child.tag) == part
            ),
            None,
        )
        if current is None:
            return None
    return _normalize_text(current.text if current is not None else None)


def _scv_submitter(assertion: ET.Element | None) -> str | None:
    if assertion is None:
        return None
    for node in assertion.iter():
        if _local_name(node.tag) == "ClinVarAccession" and node.attrib.get("SubmitterName"):
            return _normalize_text(node.attrib["SubmitterName"])
    return _first_descendant_text(assertion, {"SubmitterName", "Submitter", "Organization"})


def _scv_condition(assertion: ET.Element | None) -> str | None:
    """The submitted condition's preferred name (TraitSet/Trait/Name/ElementValue[@Type=Preferred])."""
    if assertion is None:
        return None
    for trait_set in (n for n in assertion if _local_name(n.tag) == "TraitSet"):
        values = [n for n in trait_set.iter() if _local_name(n.tag) == "ElementValue"]
        preferred = [n for n in values if n.attrib.get("Type") == "Preferred"]
        for node in preferred or values:
            text = _normalize_text(node.text)
            if text:
                return text
    return None


def _first_descendant_text(
    element: ET.Element | None,
    names: set[str],
) -> str | None:
    if element is None:
        return None
    for node in element.iter():
        if _local_name(node.tag) not in names:
            continue
        text = _normalize_text(node.text)
        if text:
            return text
        for child in node:
            child_text = _normalize_text(child.text)
            if child_text:
                return child_text
    return None


def _attribute_value(
    element: ET.Element | None,
    *,
    element_name: str,
    attribute_name: str,
    attribute_value: str,
) -> str | None:
    if element is None:
        return None
    for node in element.iter():
        if (
            _local_name(node.tag) == element_name
            and node.attrib.get(attribute_name) == attribute_value
        ):
            return _normalize_text(node.text)
    return None


def _local_name(tag: str) -> str:
    return tag if "}" not in tag else tag.rsplit("}", 1)[-1]


def _normalize_text(value: str | None) -> str | None:
    if value is None:
        return None
    value = " ".join(value.split())
    return value or None


def _row_to_assertion(row: tuple[Any, ...]) -> ClinVarAssertion:
    (
        record_type,
        accession,
        version,
        variation_id,
        rcv_json,
        genome_build,
        chromosome,
        position,
        reference,
        alternate,
        classification,
        review_status,
        condition,
        submitter,
        assertion_method,
        record_sha256,
        payload_json,
    ) = row
    return ClinVarAssertion(
        record_type=record_type,
        accession=accession,
        version=version,
        variation_id=variation_id,
        rcv_accessions=tuple(json.loads(rcv_json or "[]")),
        genome_build=genome_build,
        chromosome=chromosome,
        position=int(position),
        reference=reference,
        alternate=alternate,
        classification=classification,
        review_status=review_status,
        condition=condition,
        submitter=submitter,
        assertion_method=assertion_method,
        record_sha256=record_sha256,
        payload=json.loads(payload_json),
    )
