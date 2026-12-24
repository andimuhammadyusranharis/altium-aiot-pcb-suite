"""Altium `.PcbDoc` (OLE2 Compound Binary & ASCII) layout inspector.

Parses:
- `Board6/Data`      : Board outline bounding box, copper layer stack, sheet/origin metadata
- `Components6/Data` : Placed footprints, coordinates (mm), layer (`TOP`/`BOTTOM`), rotation
- `Nets6/Data`       : PCB net names
- `Rules6/Data`      : Design rules (Clearance, Width, ShortCircuit, DifferentialPairsRouting, etc.)
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from cli_anything.altium.utils import ole_reader


SMALL_SMD_RE = re.compile(r"(?:^|[_-])(01005|0201|0402)(?:$|[_-])", re.IGNORECASE)
PROTOTYPE_LIMIT_MM = 100.0


def _load_pcb_streams(path: str | os.PathLike[str]) -> dict[str, Any]:
    """Load `Board6`, `Components6`, `Nets6`, and `Rules6` records from OLE2 or ASCII `.PcbDoc`."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"PCB file not found: {file_path}")

    if ole_reader.is_ole_file(file_path):
        return {
            "container_format": "ole2",
            "board": ole_reader.read_ole_stream_records(file_path, "Board6/Data"),
            "components": ole_reader.read_ole_stream_records(file_path, "Components6/Data"),
            "nets": ole_reader.read_ole_stream_records(file_path, "Nets6/Data"),
            "rules": ole_reader.read_ole_stream_records(
                file_path, "Rules6/Data", has_u16_prefix=True
            ),
        }

    ascii_records = ole_reader.read_ascii_records(file_path)
    board, comps, nets, rules = [], [], [], []
    for rec in ascii_records:
        rec_kind = rec.get("RECORD", "").upper()
        if rec_kind == "BOARD":
            board.append(rec)
        elif rec_kind == "COMPONENT":
            comps.append(rec)
        elif rec_kind == "NET":
            nets.append(rec)
        elif rec_kind == "RULE":
            rules.append(rec)
    return {
        "container_format": "ascii",
        "board": board,
        "components": comps,
        "nets": nets,
        "rules": rules,
    }


def _extract_board_dimensions_mm(board_records: list[dict[str, str]]) -> dict[str, float]:
    """Calculate board width and height in millimeters from `Board6/Data`."""
    if not board_records:
        return {"width_mm": 0.0, "height_mm": 0.0}
    rec = board_records[0]

    # Case 1: Explicit OUTLINE / VX/VY vertices in Board6
    xs: list[float] = []
    ys: list[float] = []
    for key, val in rec.items():
        if re.fullmatch(r"VX\d+", key):
            xs.append(ole_reader.parse_coord_to_mm(val))
        elif re.fullmatch(r"VY\d+", key):
            ys.append(ole_reader.parse_coord_to_mm(val))
    if len(xs) >= 2 and len(ys) >= 2:
        return {
            "width_mm": round(max(xs) - min(xs), 3),
            "height_mm": round(max(ys) - min(ys), 3),
        }

    # Case 2: Explicit BOARDWIDTH / BOARDHEIGHT or SHEETWIDTH / SHEETHEIGHT
    if "BOARDWIDTH" in rec and "BOARDHEIGHT" in rec:
        return {
            "width_mm": round(ole_reader.parse_coord_to_mm(rec["BOARDWIDTH"]), 3),
            "height_mm": round(ole_reader.parse_coord_to_mm(rec["BOARDHEIGHT"]), 3),
        }
    if "ORIGINX" in rec and "EXTENTX" in rec:
        return {
            "width_mm": round(ole_reader.parse_coord_to_mm(rec.get("EXTENTX")), 3),
            "height_mm": round(ole_reader.parse_coord_to_mm(rec.get("EXTENTY")), 3),
        }
    if "SHEETWIDTH" in rec and "SHEETHEIGHT" in rec:
        return {
            "width_mm": round(ole_reader.parse_coord_to_mm(rec["SHEETWIDTH"]), 3),
            "height_mm": round(ole_reader.parse_coord_to_mm(rec["SHEETHEIGHT"]), 3),
        }
    return {"width_mm": 0.0, "height_mm": 0.0}


def _extract_signal_layers(board_records: list[dict[str, str]]) -> list[str]:
    """Identify enabled copper signal/plane layers from `Board6/Data`."""
    if not board_records:
        return ["TOP", "BOTTOM"]
    rec = board_records[0]
    layers: list[str] = []

    # Modern V9 stack (`LAYER1NAME`, `LAYER2NAME`... or `SIGNALSLAYERCOUNT`)
    idx = 1
    while idx <= 64:
        name_key = f"V9_STACK_LAYER{idx}_NAME"
        legacy_key = f"LAYER{idx}NAME"
        layer_name = rec.get(name_key) or rec.get(legacy_key)
        if layer_name:
            mech = rec.get(f"LAYER{idx}MECHENABLED", "FALSE").upper()
            if "MECHANICAL" not in layer_name.upper() and mech not in {"TRUE", "T", "1"}:
                layers.append(layer_name)
        idx += 1

    if not layers:
        raw_count = rec.get("SIGNALLAYERSCOUNT") or rec.get("COPPERLAYERS")
        if raw_count and raw_count.isdigit():
            count = int(raw_count)
            if count == 2:
                return ["Top Layer", "Bottom Layer"]
            if count == 4:
                return ["Top Layer", "Mid-Layer 1", "Mid-Layer 2", "Bottom Layer"]
            return [f"Layer {i + 1}" for i in range(count)]
        return ["Top Layer", "Bottom Layer"]
    return layers


def board_info(path: str | os.PathLike[str]) -> dict[str, Any]:
    """Return board dimensions, copper layer stack, counts, and prototype-envelope check."""
    file_path = Path(path).resolve()
    streams = _load_pcb_streams(file_path)
    dims = _extract_board_dimensions_mm(streams["board"])
    copper_layers = _extract_signal_layers(streams["board"])
    width_mm = dims["width_mm"]
    height_mm = dims["height_mm"]

    fits_prototype_envelope = (
        0.0 < width_mm <= PROTOTYPE_LIMIT_MM and 0.0 < height_mm <= PROTOTYPE_LIMIT_MM
    )

    return {
        "path": str(file_path),
        "filename": file_path.name,
        "container_format": streams["container_format"],
        "width_mm": width_mm,
        "height_mm": height_mm,
        "fits_100x100mm_envelope": fits_prototype_envelope,
        "copper_layer_count": len(copper_layers),
        "copper_layers": copper_layers,
        "footprint_count": len(streams["components"]),
        "net_count": len(streams["nets"]),
        "rule_count": len(streams["rules"]),
    }


def list_footprints(path: str | os.PathLike[str]) -> dict[str, Any]:
    """List placed PCB footprints with coordinates (mm), side, rotation, and hand-solder warnings."""
    file_path = Path(path).resolve()
    streams = _load_pcb_streams(file_path)
    footprints: list[dict[str, Any]] = []
    hand_solder_warnings: list[dict[str, str]] = []

    for rec in streams["components"]:
        designator = rec.get("SOURCEDESIGNATOR") or rec.get("DESIGNATOR") or ""
        pattern = rec.get("PATTERN", "")
        layer = rec.get("LAYER", "TOP")
        x_mm = ole_reader.parse_coord_to_mm(rec.get("X"))
        y_mm = ole_reader.parse_coord_to_mm(rec.get("Y"))
        rotation = float(rec.get("ROTATION", "0") or 0.0)
        comment = rec.get("COMMENT", "")

        small_match = SMALL_SMD_RE.search(pattern)
        hand_solderable = small_match is None
        if not hand_solderable:
            hand_solder_warnings.append(
                {
                    "designator": designator,
                    "footprint": pattern,
                    "issue": "tiny_smd_package",
                    "detail": f"Footprint '{pattern}' uses {small_match.group(1)} (<0603), difficult for hand assembly.",
                }
            )

        footprints.append(
            {
                "designator": designator,
                "footprint": pattern,
                "comment": comment,
                "layer": layer,
                "x_mm": round(x_mm, 3),
                "y_mm": round(y_mm, 3),
                "rotation_deg": rotation,
                "hand_solderable": hand_solderable,
            }
        )

    footprints.sort(key=lambda f: f["designator"])
    return {
        "path": str(file_path),
        "footprint_count": len(footprints),
        "hand_solder_warning_count": len(hand_solder_warnings),
        "hand_solder_warnings": hand_solder_warnings,
        "footprints": footprints,
    }


def list_pcb_nets(path: str | os.PathLike[str]) -> dict[str, Any]:
    """List all nets stored inside a `.PcbDoc` (`Nets6/Data`)."""
    file_path = Path(path).resolve()
    streams = _load_pcb_streams(file_path)
    nets = sorted({rec.get("NAME", "") for rec in streams["nets"] if rec.get("NAME")})
    return {
        "path": str(file_path),
        "net_count": len(nets),
        "nets": nets,
    }


def list_rules(path: str | os.PathLike[str]) -> dict[str, Any]:
    """List design rules stored inside a `.PcbDoc` (`Rules6/Data`)."""
    file_path = Path(path).resolve()
    streams = _load_pcb_streams(file_path)
    rules: list[dict[str, Any]] = []
    for rec in streams["rules"]:
        rule_entry: dict[str, Any] = {
            "name": rec.get("NAME", ""),
            "kind": rec.get("RULEKIND", ""),
            "enabled": rec.get("ENABLED", "TRUE").upper() in {"TRUE", "T", "1"},
            "scope1": rec.get("SCOPE1EXPRESSION", "All"),
            "scope2": rec.get("SCOPE2EXPRESSION", "All"),
        }
        if "GAP" in rec:
            rule_entry["gap_mm"] = ole_reader.parse_coord_to_mm(rec["GAP"])
        if "MINLIMIT" in rec:
            rule_entry["min_width_mm"] = ole_reader.parse_coord_to_mm(rec["MINLIMIT"])
        if "PREFEREDLIMIT" in rec or "PREFERREDLIMIT" in rec:
            pref = rec.get("PREFEREDLIMIT") or rec.get("PREFERREDLIMIT")
            rule_entry["preferred_width_mm"] = ole_reader.parse_coord_to_mm(pref)
        if "MAXLIMIT" in rec:
            rule_entry["max_width_mm"] = ole_reader.parse_coord_to_mm(rec["MAXLIMIT"])
        rules.append(rule_entry)

    return {
        "path": str(file_path),
        "rule_count": len(rules),
        "rules": rules,
    }
