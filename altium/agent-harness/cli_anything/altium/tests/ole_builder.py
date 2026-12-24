"""Pure-Python MS-CFB v3 (OLE2 Compound File Binary) builder for unit test fixtures.

Generates spec-compliant OLE2 containers (`0xD0CF11E0A1B11AE1`) readable by
`olefile.OleFileIO` so `test_core.py` exercises the exact binary OLE2 code paths
used on real Altium Designer `.SchDoc` and `.PcbDoc` files without needing
proprietary binary blobs checked into Git.
"""

from __future__ import annotations

import struct
from pathlib import Path


OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
SECTOR_SIZE = 512
MIN_REGULAR_STREAM_SIZE = 4096  # >= ulMiniSectorCutoff so streams use standard FAT sectors
FREESECT = 0xFFFFFFFF
ENDOFCHAIN = 0xFFFFFFFE
FATSECT = 0xFFFFFFFD
NOSTREAM = 0xFFFFFFFF


def pack_altium_blocks(records: list[str], *, u16_prefix: bool = False) -> bytes:
    """Pack pipe-delimited Altium strings into length-prefixed binary parameter blocks."""
    chunks: list[bytes] = []
    for idx, text in enumerate(records):
        payload = text.encode("utf-8") + b"\x00"
        if u16_prefix:
            chunks.append(struct.pack("<HI", idx, len(payload)) + payload)
        else:
            chunks.append(struct.pack("<I", len(payload)) + payload)
    raw = b"".join(chunks)
    # Pad with trailing zero-length blocks to >= 4096 bytes for regular FAT sectors
    if len(raw) < MIN_REGULAR_STREAM_SIZE:
        raw += b"\x00" * (MIN_REGULAR_STREAM_SIZE - len(raw))
    return raw


def _cfb_sort_key(name: str) -> tuple[int, str]:
    return (len(name), name.upper())


def _build_bst(indices_and_names: list[tuple[int, str]]) -> tuple[int, dict[int, tuple[int, int]]]:
    """Build a balanced binary search tree for MS-CFB directory siblings."""
    sorted_items = sorted(indices_and_names, key=lambda item: _cfb_sort_key(item[1]))
    links: dict[int, tuple[int, int]] = {}

    def rec(sub: list[tuple[int, str]]) -> int:
        if not sub:
            return NOSTREAM
        mid = len(sub) // 2
        node_idx, _ = sub[mid]
        left_idx = rec(sub[:mid])
        right_idx = rec(sub[mid + 1 :])
        links[node_idx] = (left_idx, right_idx)
        return node_idx

    root_child = rec(sorted_items)
    return root_child, links


def _pack_dir_entry(
    name: str,
    obj_type: int,
    *,
    left_sib: int = NOSTREAM,
    right_sib: int = NOSTREAM,
    child_id: int = NOSTREAM,
    start_sect: int = ENDOFCHAIN,
    stream_size: int = 0,
) -> bytes:
    utf16 = (name + "\x00").encode("utf-16le")
    if len(utf16) > 64:
        raise ValueError(f"Directory entry name too long: {name}")
    name_buf = utf16.ljust(64, b"\x00")
    return struct.pack(
        "<64sHBBIII16sIQQIQ",
        name_buf,
        len(utf16),
        obj_type,  # 5=Root, 1=Storage, 2=Stream, 0=Unallocated
        1,         # Color: 1=Black
        left_sib,
        right_sib,
        child_id,
        b"\x00" * 16,
        0,
        0,
        0,
        start_sect,
        stream_size,
    )


def write_ole2_file(path: Path, streams: dict[str, bytes]) -> Path:
    """Write a valid MS-CFB v3 OLE2 Compound File supporting 1-level and 2-level paths."""
    # Group streams into root streams and 1-level storages (e.g., "Board6/Data")
    root_children: list[tuple[str, str]] = []  # (name, "stream"|"storage")
    storage_streams: dict[str, list[tuple[str, bytes]]] = {}
    root_stream_data: dict[str, bytes] = {}

    for full_name, raw in streams.items():
        padded = raw if len(raw) >= MIN_REGULAR_STREAM_SIZE else raw.ljust(MIN_REGULAR_STREAM_SIZE, b"\x00")
        if "/" in full_name:
            storage_name, child_name = full_name.split("/", 1)
            if storage_name not in storage_streams:
                storage_streams[storage_name] = []
                root_children.append((storage_name, "storage"))
            storage_streams[storage_name].append((child_name, padded))
        else:
            root_stream_data[full_name] = padded
            root_children.append((full_name, "stream"))

    # Assign directory entry IDs: 0 = Root Entry
    dir_specs: list[dict] = [
        {"name": "Root Entry", "type": 5, "data": None, "children": []},
    ]
    root_child_nodes: list[tuple[int, str]] = []
    for name, kind in root_children:
        idx = len(dir_specs)
        root_child_nodes.append((idx, name))
        if kind == "stream":
            dir_specs.append({"name": name, "type": 2, "data": root_stream_data[name], "children": []})
        else:
            dir_specs.append({"name": name, "type": 1, "data": None, "children": []})

    # Add child streams under each storage
    for idx, spec in list(enumerate(dir_specs)):
        if spec["type"] == 1:
            sub_nodes: list[tuple[int, str]] = []
            for child_name, payload in storage_streams[spec["name"]]:
                c_idx = len(dir_specs)
                sub_nodes.append((c_idx, child_name))
                dir_specs.append({"name": child_name, "type": 2, "data": payload, "children": []})
            spec["children"] = sub_nodes

    # Compute directory sectors count (4 entries per 512-byte sector)
    num_dir_entries = len(dir_specs)
    num_dir_sectors = (num_dir_entries + 3) // 4

    # Sector layout:
    # Sector 0 : FAT (supports up to 128 sectors = 64 KB; if larger, allocate 2 FAT sectors)
    # First calculate total stream sectors
    stream_sector_counts = [
        (len(s["data"]) + SECTOR_SIZE - 1) // SECTOR_SIZE if s["data"] is not None else 0
        for s in dir_specs
    ]
    total_non_fat_sectors = num_dir_sectors + sum(stream_sector_counts)
    num_fat_sectors = max(1, (total_non_fat_sectors + 128) // 128)

    fat: list[int] = [FATSECT] * num_fat_sectors
    first_dir_sector = num_fat_sectors

    # Chain directory sectors
    for i in range(num_dir_sectors):
        curr = first_dir_sector + i
        nxt = (curr + 1) if (i + 1 < num_dir_sectors) else ENDOFCHAIN
        fat.append(nxt)

    # Allocate sectors for each stream
    stream_Data_blobs: list[bytes] = []
    for s_idx, spec in enumerate(dir_specs):
        if spec["data"] is None:
            spec["start_sect"] = ENDOFCHAIN if spec["type"] == 5 else 0
            spec["size"] = 0
            continue
        data = spec["data"]
        n_sects = stream_sector_counts[s_idx]
        start_sect = len(fat)
        spec["start_sect"] = start_sect
        spec["size"] = len(data)
        for i in range(n_sects):
            curr = start_sect + i
            nxt = (curr + 1) if (i + 1 < n_sects) else ENDOFCHAIN
            fat.append(nxt)
        stream_Data_blobs.append(data.ljust(n_sects * SECTOR_SIZE, b"\x00"))

    # Resolve RB-tree sibling/child pointers
    root_child_id, sibling_links = _build_bst(root_child_nodes)
    dir_specs[0]["child_id"] = root_child_id
    dir_specs[0]["left"] = NOSTREAM
    dir_specs[0]["right"] = NOSTREAM

    for idx, (left_id, right_id) in sibling_links.items():
        dir_specs[idx]["left"] = left_id
        dir_specs[idx]["right"] = right_id
        dir_specs[idx].setdefault("child_id", NOSTREAM)

    for spec in dir_specs:
        if spec["type"] == 1:
            sub_root, sub_links = _build_bst(spec["children"])
            spec["child_id"] = sub_root
            for c_idx, (l_id, r_id) in sub_links.items():
                dir_specs[c_idx]["left"] = l_id
                dir_specs[c_idx]["right"] = r_id
                dir_specs[c_idx]["child_id"] = NOSTREAM

    # Serialize Directory sectors
    dir_bytes_list: list[bytes] = []
    for spec in dir_specs:
        dir_bytes_list.append(
            _pack_dir_entry(
                spec["name"],
                spec["type"],
                left_sib=spec.get("left", NOSTREAM),
                right_sib=spec.get("right", NOSTREAM),
                child_id=spec.get("child_id", NOSTREAM),
                start_sect=spec["start_sect"],
                stream_size=spec["size"],
            )
        )
    while len(dir_bytes_list) < num_dir_sectors * 4:
        dir_bytes_list.append(b"\x00" * 128)
    dir_blob = b"".join(dir_bytes_list)

    # Serialize FAT sectors
    max_fat_entries = num_fat_sectors * 128
    while len(fat) < max_fat_entries:
        fat.append(FREESECT)
    fat_blob = struct.pack(f"<{max_fat_entries}I", *fat)

    # Serialize 512-byte Header
    difat = [i for i in range(num_fat_sectors)] + [FREESECT] * (109 - num_fat_sectors)
    header = struct.pack(
        "<8s16sHHHHH6sIIIIIIIII",
        OLE2_MAGIC,
        b"\x00" * 16,
        0x003E,
        0x0003,
        0xFFFE,
        9,
        6,
        b"\x00" * 6,
        0,                  # csectDir (0 for v3)
        num_fat_sectors,    # csectFat
        first_dir_sector,   # sectDirStart
        0,
        MIN_REGULAR_STREAM_SIZE,
        ENDOFCHAIN,         # sectMiniFatStart
        0,
        ENDOFCHAIN,         # sectDifatStart
        0,
    ) + struct.pack("<109I", *difat)

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(header + fat_blob + dir_blob + b"".join(stream_Data_blobs))
    return path
