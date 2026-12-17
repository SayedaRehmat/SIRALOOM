"""Bring a delivered VCF into the compression the toolchain needs, without changing its content.

Laboratories often compress VCFs with plain ``gzip`` (or a LIMS does it for them). The VCF
specification and htslib's indexed access expect BGZF (``bgzip``), and SIRALOOM's strict validator
refuses ordinary gzip. The text inside is the same either way, so instead of refusing the file,
intake re-compresses ordinary gzip to BGZF: the uncompressed bytes are identical (verified by
SHA-256 of the uncompressed stream on both sides), and the delivered file's checksum and size are
recorded with the artifact.

Pure Python (zlib), so the API container needs no htslib.
"""

from __future__ import annotations

import gzip
import hashlib
import struct
import zlib
from pathlib import Path

# A BGZF block holds at most 64 KiB; htslib writes 0xff00 bytes of input per block.
_BLOCK_INPUT = 0xFF00
_BGZF_EOF = bytes.fromhex("1f8b08040000000000ff0600424302001b0003000000000000000000")


class VCFCompressionError(ValueError):
    def __init__(self, message: str, code: str):
        super().__init__(message)
        self.code = code


def compression_of(path: str | Path) -> str:
    """``BGZF``, ``GZIP`` (ordinary gzip), ``PLAIN``, or ``OTHER`` (bzip2, xz, zip, zstd)."""
    with Path(path).open("rb") as handle:
        head = handle.read(18)
    if head[:3] == b"\x1f\x8b\x08":
        flags = head[3]
        if flags & 4 and len(head) >= 16 and head[12:14] == b"BC":
            return "BGZF"
        return "GZIP"
    if head[:3] == b"BZh" or head[:6] == b"\xfd7zXZ\x00" or head[:4] in {b"PK\x03\x04", b"\x28\xb5\x2f\xfd"}:
        return "OTHER"
    return "PLAIN"


def _bgzf_block(data: bytes, level: int) -> bytes:
    compressor = zlib.compressobj(level, zlib.DEFLATED, -15)
    payload = compressor.compress(data) + compressor.flush()
    if len(payload) + 26 > 65536:  # incompressible input: store it
        compressor = zlib.compressobj(0, zlib.DEFLATED, -15)
        payload = compressor.compress(data) + compressor.flush()
    block_size = len(payload) + 25
    header = b"\x1f\x8b\x08\x04\x00\x00\x00\x00\x00\xff\x06\x00BC\x02\x00" + struct.pack("<H", block_size)
    return header + payload + struct.pack("<II", zlib.crc32(data) & 0xFFFFFFFF, len(data))


def gzip_to_bgzf(source: str | Path, destination: str | Path, *, level: int = 6) -> dict:
    """Re-compress an ordinary gzip file (single or multi-member) as BGZF; content is unchanged."""
    source, destination = Path(source), Path(destination)
    delivered = hashlib.sha256()
    with source.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            delivered.update(chunk)
    content_in = hashlib.sha256()
    uncompressed = 0
    pending = bytearray()
    try:
        with gzip.open(source, "rb") as reader, destination.open("wb") as writer:
            for chunk in iter(lambda: reader.read(4 * 1024 * 1024), b""):
                content_in.update(chunk)
                uncompressed += len(chunk)
                pending += chunk
                while len(pending) >= _BLOCK_INPUT:
                    writer.write(_bgzf_block(bytes(pending[:_BLOCK_INPUT]), level))
                    del pending[:_BLOCK_INPUT]
            if pending:
                writer.write(_bgzf_block(bytes(pending), level))
            writer.write(_BGZF_EOF)
    except (OSError, EOFError, zlib.error) as exc:
        destination.unlink(missing_ok=True)
        raise VCFCompressionError(
            f"The gzip file is damaged or truncated and cannot be read to its end: {exc}. "
            "Upload the file again from the laboratory's copy.",
            code="VCF_GZIP_CORRUPT",
        ) from exc
    # Verify: the BGZF output decompresses to exactly the same bytes.
    content_out = hashlib.sha256()
    with gzip.open(destination, "rb") as check:
        for chunk in iter(lambda: check.read(4 * 1024 * 1024), b""):
            content_out.update(chunk)
    if content_out.hexdigest() != content_in.hexdigest():
        destination.unlink(missing_ok=True)
        raise VCFCompressionError("Re-compression changed the content; the file was not stored.",
                                  code="VCF_RECOMPRESSION_MISMATCH")
    return {
        "from": "GZIP",
        "to": "BGZF",
        "delivered_sha256": delivered.hexdigest(),
        "delivered_size_bytes": source.stat().st_size,
        "uncompressed_sha256": content_in.hexdigest(),
        "uncompressed_size_bytes": uncompressed,
    }


class BGZFWriter:
    """Minimal binary BGZF writer (``with BGZFWriter(path) as out: out.write(b"...")``)."""

    def __init__(self, path: str | Path, level: int = 3):
        self._handle = Path(path).open("wb")  # noqa: SIM115 (closed by close())
        self._pending = bytearray()
        self._level = level

    def write(self, data: bytes) -> None:
        self._pending += data
        while len(self._pending) >= _BLOCK_INPUT:
            self._handle.write(_bgzf_block(bytes(self._pending[:_BLOCK_INPUT]), self._level))
            del self._pending[:_BLOCK_INPUT]

    def close(self) -> None:
        if self._handle.closed:
            return
        if self._pending:
            self._handle.write(_bgzf_block(bytes(self._pending), self._level))
            self._pending.clear()
        self._handle.write(_BGZF_EOF)
        self._handle.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
