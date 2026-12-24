"""Fast-Read OLE2 Compound Binary & ASCII stream parser for Altium Designer.

Supports:
- Binary OLE2 `.SchDoc` (`FileHeader`, `Additional`) and `.PcbDoc`
  (`Board6/Data`, `Components6/Data`, `Nets6/Data`, `Rules6/Data`, `Classes6/Data`)
- Altium ASCII `.SchDoc` and `.PcbDoc` pipe-delimited record files

Strictly read-only so binary Altium documents are never corrupted.
"""

from __future__ import annotations

import os
import re
import struct
from pathlib import Path
from typing import Any

import olefile


OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_UTF8_KEY_PREFIX = "%UTF8%"
_PIPE_RECORD_RE = re.compile(rb"\|[A-Za-z0-9_%.\[\]]+=[^\x00\r\n]*")


def is_ole_file(path: str | os.PathLike[str]) -> bool:
    """Return True if *path* starts with the MS-CFB (OLE2) magic signature."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"Altium file not found: {file_path}")
    with file_path.open("rb") as handle:
        header = handle.read(8)
    return header == OLE2_MAGIC


def list_ole_streams(path: str | os.PathLike[str]) -> list[str]:
    """Return slash-joined stream paths inside an OLE2 Compound File."""
    if not is_ole_file(path):
        return []
    with olefile.OleFileIO(str(path)) as ole:
        return ["/".join(parts) for parts in ole.listdir(streams=True, storages=False)]


def parse_pipe_record(raw_line: str) -> dict[str, str]:
    """Parse an Altium `|KEY=VALUE|KEY2=VALUE2|` string into a normalized dict.

    Handles `%UTF8%KEY=VALUE` pairs by preserving UTF-8 values under `KEY`
    (preferring UTF-8 keys over legacy ANSI duplicates).
    """
    result: dict[str, str] = {}
    utf8_keys: set[str] = set()
    stripped = raw_line.strip().strip("\x00")
    if not stripped:
        return result

    for token in stripped.split("|"):
        if not token or "=" not in token:
            continue
        key, value = token.split("=", 1)
        key = key.strip()
        value = value.strip("\x00\r\n")
        if not key:
            continue
        if key.upper().startswith(_UTF8_KEY_PREFIX):
            clean_key = key[len(_UTF8_KEY_PREFIX):].upper()
            result[clean_key] = value
            utf8_keys.add(clean_key)
        else:
            clean_key = key.upper()
            if clean_key not in utf8_keys:
                result[clean_key] = value
    return result


def _decode_bytes(payload: bytes) -> str:
    payload = payload.rstrip(b"\x00")
    try:
        return payload.decode("utf-8")
    except UnicodeDecodeError:
        return payload.decode("cp1252", errors="replace")


def extract_parameter_blocks(
    raw_bytes: bytes,
    *,
    has_u16_prefix: bool = False,
) -> list[dict[str, str]]:
    """Decode length-prefixed pipe-delimited blocks from an Altium OLE stream.

    Supports:
    1. Standard 4-byte header (`size = hdr & 0x00FFFFFF`, `flags = hdr >> 24`),
       used in `.SchDoc` (`FileHeader`, `Additional`) and `.PcbDoc`
       (`Board6/Data`, `Components6/Data`, `Nets6/Data`, `Classes6/Data`).
    2. 2-byte index prefix + 4-byte length header (`has_u16_prefix=True`),
       used in `.PcbDoc` `Rules6/Data`.
    3. Resilient regex fallback when binary primitive headers interleave with
       `|KEY=VALUE|` blocks.
    """
    records: list[dict[str, str]] = []
    n = len(raw_bytes)
    pos = 0
    sequential_ok = True

    while pos < n:
        if has_u16_prefix:
            if pos + 6 > n:
                sequential_ok = False
                break
            _prefix_idx = struct.unpack_from("<H", raw_bytes, pos)[0]
            raw_len = struct.unpack_from("<I", raw_bytes, pos + 2)[0]
            size = raw_len & 0x00FFFFFF
            flags = (raw_len >> 24) & 0xFF
            header_len = 6
        else:
            if pos + 4 > n:
                sequential_ok = False
                break
            raw_len = struct.unpack_from("<I", raw_bytes, pos)[0]
            size = raw_len & 0x00FFFFFF
            flags = (raw_len >> 24) & 0xFF
            header_len = 4

        if size == 0:
            pos += header_len
            continue
        if pos + header_len + size > n:
            sequential_ok = False
            break

        chunk = raw_bytes[pos + header_len : pos + header_len + size]
        pos += header_len + size

        if flags == 0 and (b"=" in chunk):
            text = _decode_bytes(chunk)
            if "|" in text or "=" in text:
                parsed = parse_pipe_record(text)
                if parsed:
                    records.append(parsed)

    if records and sequential_ok:
        return records

    # Fallback scan for pipe-delimited blocks embedded inside mixed streams
    fallback_records: list[dict[str, str]] = list(records)
    if not fallback_records:
        for match in _PIPE_RECORD_RE.finditer(raw_bytes):
            parsed = parse_pipe_record(_decode_bytes(match.group(0)))
            if parsed:
                fallback_records.append(parsed)
    return fallback_records


def read_ole_stream_records(
    path: str | os.PathLike[str],
    stream_name: str,
    *,
    has_u16_prefix: bool = False,
) -> list[dict[str, str]]:
    """Read parameter records from a single stream inside an OLE2 file."""
    stream_parts = stream_name.split("/")
    with olefile.OleFileIO(str(path)) as ole:
        if not ole.exists(stream_parts):
            return []
        raw_bytes = ole.openstream(stream_parts).read()
    return extract_parameter_blocks(raw_bytes, has_u16_prefix=has_u16_prefix)


def read_ascii_records(path: str | os.PathLike[str]) -> list[dict[str, str]]:
    """Read pipe-delimited records from an Altium ASCII `.SchDoc` or `.PcbDoc`."""
    raw = Path(path).read_bytes()
    text = _decode_bytes(raw)
    records: list[dict[str, str]] = []
    for line in text.splitlines():
        line_stripped = line.strip()
        if not line_stripped or "=" not in line_stripped:
            continue
        if "|" in line_stripped:
            parsed = parse_pipe_record(line_stripped)
            if parsed:
                records.append(parsed)
    return records


def parse_coord_to_mm(raw_value: str | int | float | None) -> float:
    """Convert an Altium coordinate/dimension token into millimeters.

    Handles:
    - Explicit units: `'100mil'`, `'25.4mm'`, `'1.5in'`
    - Schematic DXP units (`1 unit = 10 mil`, or fractional `LOCATION.X` + `LOCATION.X_FRAC`)
    - Raw PCB internal integer units (`10000 internal units = 1 mil = 0.0254 mm`)
    """
    if raw_value is None:
        return 0.0
    if isinstance(raw_value, (int, float)):
        return round((float(raw_value) / 10000.0) * 0.0254, 4)

    token = str(raw_value).strip().lower()
    if not token:
        return 0.0
    try:
        if token.endswith("mm"):
            return round(float(token[:-2].strip()), 4)
        if token.endswith("mil") or token.endswith("mils"):
            num = token.rstrip("mils").strip()
            return round(float(num) * 0.0254, 4)
        if token.endswith("in"):
            return round(float(token[:-2].strip()) * 25.4, 4)
        val = float(token)
        # Heuristic: raw Altium PCB internal coordinates are scaled by 1e4 per mil
        if abs(val) >= 10000.0:
            return round((val / 10000.0) * 0.0254, 4)
        return round(val * 0.0254, 4)
    except ValueError:
        return 0.0


def inspect_container(path: str | os.PathLike[str]) -> dict[str, Any]:
    """Return low-level container format metadata (`ole2` vs `ascii`)."""
    file_path = Path(path).resolve()
    ole = is_ole_file(file_path)
    streams = list_ole_streams(file_path) if ole else []
    return {
        "path": str(file_path),
        "filename": file_path.name,
        "extension": file_path.suffix,
        "size_bytes": file_path.stat().st_size,
        "container_format": "ole2" if ole else "ascii",
        "streams": streams,
    }
