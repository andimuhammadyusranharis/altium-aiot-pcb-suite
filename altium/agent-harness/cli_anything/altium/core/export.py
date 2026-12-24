"""Export utilities for BOM CSV (JLCPCB format) and Phase 2 fabrication hooks."""

from __future__ import annotations

import csv
import os
from pathlib import Path
from typing import Any


def export_jlcpcb_bom_csv(bom_data: dict[str, Any], output_path: str | os.PathLike[str]) -> dict[str, Any]:
    """Write consolidated BOM items in JLCPCB standard 4-column CSV format.

    Columns: `Comment,Designator,Footprint,LCSC Part #`
    """
    target = Path(output_path).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    items = bom_data.get("items", [])

    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for row in items:
            writer.writerow(
                [
                    row.get("value") or row.get("comment", ""),
                    ",".join(row.get("designators", [])),
                    row.get("footprint", ""),
                    row.get("lcsc_part", ""),
                ]
            )

    return {
        "exported": True,
        "format": "jlcpcb-bom-csv",
        "path": str(target),
        "line_items": len(items),
        "size_bytes": target.stat().st_size,
    }
