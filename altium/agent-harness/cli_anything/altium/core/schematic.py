"""Altium `.SchDoc` (OLE2 Compound Binary & ASCII) schematic inspector and BOM extractor.

Parses Altium Schematic Capture v5.0 record trees:
- RECORD=1  : Component
- RECORD=2  : Pin
- RECORD=17 : Power Port (GND, +3V3, +5V, VBUS, etc.)
- RECORD=25 : Net Label (I2C_SDA, I2C_SCL, SPI_MOSI, etc.)
- RECORD=27 : Wire
- RECORD=29 : Junction
- RECORD=34 : Designator (U1, R1, C1, J1, etc.)
- RECORD=41 : Parameter (Value, Comment, LCSC, Manufacturer Part Number, etc.)
- RECORD=44 : Implementation List (owned by Component)
- RECORD=45 : Footprint / Model Implementation (`MODELTYPE=PCBLIB`, `MODELNAME=...`)
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from cli_anything.altium.utils import ole_reader


LCSC_KEYS = ("LCSC", "LCSC PART", "LCSC PART #", "LCSC PART NUMBER", "JLCPCB PART #", "SUPPLIER PART NUMBER 1")
MPN_KEYS = ("MPN", "MANUFACTURER PART NUMBER", "PART NUMBER", "MFG PART NUMBER")
VALUE_KEYS = ("VALUE", "COMMENT")

PIN_ELECTRICAL_TYPES = {
    "0": "Input",
    "1": "IO",
    "2": "Output",
    "3": "OpenCollector",
    "4": "Passive",
    "5": "HiZ",
    "6": "OpenEmitter",
    "7": "Power",
}


def _load_schematic_records(path: str | os.PathLike[str]) -> tuple[str, list[dict[str, str]]]:
    """Load raw records from either an OLE2 binary `.SchDoc` or ASCII `.SchDoc`."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"Schematic file not found: {file_path}")

    if ole_reader.is_ole_file(file_path):
        records = ole_reader.read_ole_stream_records(file_path, "FileHeader")
        extra = ole_reader.read_ole_stream_records(file_path, "Additional")
        if extra:
            # Drop duplicate header record if Additional has its own |HEADER=...|
            if extra and "HEADER" in extra[0] and "RECORD" not in extra[0]:
                extra = extra[1:]
            records.extend(extra)
        return "ole2", records

    return "ascii", ole_reader.read_ascii_records(file_path)


def _split_header_and_indexed_records(
    raw_records: list[dict[str, str]],
) -> tuple[dict[str, str], list[dict[str, str]]]:
    """Separate the file-level `|HEADER=...|` block from 0-indexed `RECORD=` items.

    In Altium `.SchDoc`, `OWNERINDEX` is a 0-based index into the list of
    records *excluding* the initial `HEADER` block.
    """
    if not raw_records:
        return {}, []
    if "HEADER" in raw_records[0] and "RECORD" not in raw_records[0]:
        return raw_records[0], raw_records[1:]
    return {}, raw_records


def _designator_sort_key(designator: str) -> tuple[str, int, str]:
    match = re.match(r"^([A-Za-z_]+)(\d+)(.*)$", designator or "")
    if not match:
        return (designator or "", 0, "")
    return (match.group(1), int(match.group(2)), match.group(3))


def parse_schematic(path: str | os.PathLike[str]) -> dict[str, Any]:
    """Parse a `.SchDoc` into components, pins, nets, power ports, and sheet stats."""
    file_path = Path(path).resolve()
    container_format, raw_records = _load_schematic_records(file_path)
    header, records = _split_header_and_indexed_records(raw_records)

    components_by_idx: dict[int, dict[str, Any]] = {}
    impl_list_to_comp: dict[int, int] = {}
    sheet_parameters: dict[str, str] = {}
    net_labels: list[dict[str, Any]] = []
    power_ports: list[dict[str, Any]] = []
    wire_count = 0
    junction_count = 0

    # Pass 1: discover components (RECORD=1) and top-level primitives
    for idx, rec in enumerate(records):
        rec_type = rec.get("RECORD", "")
        if rec_type == "1":
            components_by_idx[idx] = {
                "record_index": idx,
                "designator": rec.get("DESIGNATOR", ""),
                "lib_reference": rec.get("LIBREFERENCE", ""),
                "design_item_id": rec.get("DESIGNITEMID", ""),
                "description": rec.get("COMPONENTDESCRIPTION", ""),
                "source_library": rec.get("SOURCELIBRARYNAME", ""),
                "part_id": int(rec.get("CURRENTPARTID", "1") or "1"),
                "footprint": "",
                "footprints": [],
                "parameters": {},
                "pins": [],
            }
        elif rec_type == "17":
            net_name = rec.get("TEXT", "").strip()
            if net_name:
                power_ports.append(
                    {
                        "name": net_name,
                        "style": rec.get("STYLE", "0"),
                    }
                )
        elif rec_type == "25":
            net_name = rec.get("TEXT", "").strip()
            if net_name:
                net_labels.append({"name": net_name})
        elif rec_type == "27":
            wire_count += 1
        elif rec_type == "29":
            junction_count += 1

    # Pass 2: link Implementation Lists (RECORD=44) to parent Component
    for idx, rec in enumerate(records):
        if rec.get("RECORD") == "44":
            owner = _safe_int(rec.get("OWNERINDEX"))
            if owner in components_by_idx:
                impl_list_to_comp[idx] = owner

    # Pass 3: attach Designators (34), Parameters (41), Pins (2), Footprints (45)
    for idx, rec in enumerate(records):
        rec_type = rec.get("RECORD", "")
        owner = _safe_int(rec.get("OWNERINDEX"))

        if rec_type == "34" and owner in components_by_idx:
            des = rec.get("TEXT", "").strip()
            if des:
                components_by_idx[owner]["designator"] = des

        elif rec_type == "41":
            p_name = rec.get("NAME", "").strip()
            p_val = rec.get("TEXT", "").strip()
            if not p_name:
                continue
            if owner in components_by_idx:
                components_by_idx[owner]["parameters"][p_name] = p_val
            else:
                sheet_parameters[p_name] = p_val

        elif rec_type == "2" and owner in components_by_idx:
            elec_code = rec.get("ELECTRICAL", "4")
            components_by_idx[owner]["pins"].append(
                {
                    "number": rec.get("DESIGNATOR", ""),
                    "name": rec.get("NAME", ""),
                    "electrical": PIN_ELECTRICAL_TYPES.get(elec_code, "Passive"),
                }
            )

        elif rec_type == "45":
            model_type = rec.get("MODELTYPE", "PCBLIB").upper()
            model_name = rec.get("MODELNAME", "").strip()
            comp_idx = impl_list_to_comp.get(owner, owner if owner in components_by_idx else None)
            if comp_idx is not None and model_name and model_type == "PCBLIB":
                comp = components_by_idx[comp_idx]
                if model_name not in comp["footprints"]:
                    comp["footprints"].append(model_name)
                if rec.get("ISCURRENT", "").upper() in {"T", "TRUE", "1"} or not comp["footprint"]:
                    comp["footprint"] = model_name

    # Normalize derived component fields (value, comment, lcsc, mpn)
    components: list[dict[str, Any]] = []
    for comp in components_by_idx.values():
        params_upper = {k.upper(): v for k, v in comp["parameters"].items()}
        comment = params_upper.get("COMMENT", "") or comp["lib_reference"]
        value = params_upper.get("VALUE", "") or comment
        lcsc = _first_matching_key(params_upper, LCSC_KEYS)
        mpn = _first_matching_key(params_upper, MPN_KEYS)
        comp["comment"] = comment
        comp["value"] = value
        comp["lcsc_part"] = lcsc
        comp["mpn"] = mpn
        comp["pin_count"] = len(comp["pins"])
        components.append(comp)

    components.sort(key=lambda c: _designator_sort_key(c.get("designator", "")))

    unique_power_nets = sorted({p["name"] for p in power_ports})
    unique_signal_nets = sorted({n["name"] for n in net_labels})
    all_named_nets = sorted(set(unique_power_nets) | set(unique_signal_nets))

    return {
        "path": str(file_path),
        "filename": file_path.name,
        "container_format": container_format,
        "header": header.get("HEADER", ""),
        "record_count": len(records),
        "component_count": len(components),
        "wire_count": wire_count,
        "junction_count": junction_count,
        "power_nets": unique_power_nets,
        "signal_nets": unique_signal_nets,
        "all_named_nets": all_named_nets,
        "sheet_parameters": sheet_parameters,
        "components": components,
    }


def _safe_int(raw: str | None) -> int | None:
    if raw is None or raw == "":
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def _first_matching_key(upper_map: dict[str, str], keys: tuple[str, ...]) -> str:
    for key in keys:
        val = upper_map.get(key, "").strip()
        if val:
            return val
    return ""


def inspect_schematic(path: str | os.PathLike[str]) -> dict[str, Any]:
    """Return high-level summary of a `.SchDoc` without full pin arrays."""
    parsed = parse_schematic(path)
    return {
        "path": parsed["path"],
        "filename": parsed["filename"],
        "container_format": parsed["container_format"],
        "header": parsed["header"],
        "record_count": parsed["record_count"],
        "component_count": parsed["component_count"],
        "wire_count": parsed["wire_count"],
        "junction_count": parsed["junction_count"],
        "power_net_count": len(parsed["power_nets"]),
        "signal_net_count": len(parsed["signal_nets"]),
        "power_nets": parsed["power_nets"],
        "signal_nets": parsed["signal_nets"],
        "sheet_parameters": parsed["sheet_parameters"],
    }


def list_components(path: str | os.PathLike[str], *, include_pins: bool = False) -> dict[str, Any]:
    """List components in a `.SchDoc` with footprints, values, and sourcing IDs."""
    parsed = parse_schematic(path)
    items: list[dict[str, Any]] = []
    for comp in parsed["components"]:
        entry = {
            "designator": comp["designator"],
            "lib_reference": comp["lib_reference"],
            "value": comp["value"],
            "comment": comp["comment"],
            "footprint": comp["footprint"],
            "lcsc_part": comp["lcsc_part"],
            "mpn": comp["mpn"],
            "pin_count": comp["pin_count"],
            "description": comp["description"],
            "parameters": comp["parameters"],
        }
        if include_pins:
            entry["pins"] = comp["pins"]
        items.append(entry)
    return {
        "path": parsed["path"],
        "component_count": len(items),
        "components": items,
    }


def list_nets(path: str | os.PathLike[str]) -> dict[str, Any]:
    """List named power rails and signal net labels in a `.SchDoc`."""
    parsed = parse_schematic(path)
    return {
        "path": parsed["path"],
        "total_named_nets": len(parsed["all_named_nets"]),
        "power_nets": parsed["power_nets"],
        "signal_nets": parsed["signal_nets"],
        "all_named_nets": parsed["all_named_nets"],
    }


def extract_bom(schematic_paths: list[str | os.PathLike[str]]) -> dict[str, Any]:
    """Aggregate a consolidated Bill of Materials across one or more `.SchDoc` files.

    Flags DFM/sourcing warnings such as missing footprints, unannotated `?`
    designators, or missing LCSC/MPN sourcing metadata.
    """
    if not schematic_paths:
        raise ValueError("No schematic files provided for BOM extraction")

    grouped: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    warnings: list[dict[str, str]] = []
    total_instances = 0

    for sch_path in schematic_paths:
        parsed = parse_schematic(sch_path)
        sheet_name = parsed["filename"]
        for comp in parsed["components"]:
            total_instances += 1
            des = comp["designator"] or "?"
            val = comp["value"]
            fp = comp["footprint"]
            lcsc = comp["lcsc_part"]
            mpn = comp["mpn"]

            if "?" in des:
                warnings.append(
                    {
                        "sheet": sheet_name,
                        "designator": des,
                        "issue": "unannotated_designator",
                        "detail": f"Component '{comp['lib_reference']}' has unannotated designator '{des}'",
                    }
                )
            if not fp:
                warnings.append(
                    {
                        "sheet": sheet_name,
                        "designator": des,
                        "issue": "missing_footprint",
                        "detail": f"Component '{des}' ({val}) has no PCB footprint assigned",
                    }
                )
            if not lcsc and not mpn:
                warnings.append(
                    {
                        "sheet": sheet_name,
                        "designator": des,
                        "issue": "missing_sourcing_id",
                        "detail": f"Component '{des}' ({val}) has neither LCSC nor MPN parameter",
                    }
                )

            key = (val, fp, lcsc, mpn)
            if key not in grouped:
                grouped[key] = {
                    "value": val,
                    "comment": comp["comment"],
                    "footprint": fp,
                    "lcsc_part": lcsc,
                    "mpn": mpn,
                    "description": comp["description"],
                    "designators": [],
                    "sheets": set(),
                }
            grouped[key]["designators"].append(des)
            grouped[key]["sheets"].add(sheet_name)

    bom_lines: list[dict[str, Any]] = []
    for item in grouped.values():
        designators_sorted = sorted(item["designators"], key=_designator_sort_key)
        bom_lines.append(
            {
                "quantity": len(designators_sorted),
                "designators": designators_sorted,
                "value": item["value"],
                "comment": item["comment"],
                "footprint": item["footprint"],
                "lcsc_part": item["lcsc_part"],
                "mpn": item["mpn"],
                "description": item["description"],
                "sheets": sorted(item["sheets"]),
            }
        )

    bom_lines.sort(key=lambda row: _designator_sort_key(row["designators"][0]))

    return {
        "schematic_count": len(schematic_paths),
        "total_components": total_instances,
        "unique_line_items": len(bom_lines),
        "warning_count": len(warnings),
        "warnings": warnings,
        "items": bom_lines,
    }
