"""Altium `.rpt` DRC report parser and Fast-Read preflight auditor."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from cli_anything.altium.core import pcb as pcb_mod
from cli_anything.altium.core import project as project_mod
from cli_anything.altium.core import schematic as schematic_mod


_VIOLATIONS_COUNT_RE = re.compile(r"Violations\s+Found\s*:\s*(\d+)", re.IGNORECASE)


def parse_drc_report(report_path: str | os.PathLike[str]) -> dict[str, Any]:
    """Parse an Altium Designer text `.rpt` Design Rule Verification Report."""
    file_path = Path(report_path)
    if not file_path.is_file():
        raise FileNotFoundError(f"DRC report not found: {file_path}")
    text = file_path.read_text(encoding="utf-8", errors="replace")

    total_violations = 0
    match = _VIOLATIONS_COUNT_RE.search(text)
    if match:
        total_violations = int(match.group(1))

    rule_summaries: list[dict[str, Any]] = []
    for line in text.splitlines():
        parts = [col.strip() for col in re.split(r"\s{2,}|\t+", line.strip()) if col.strip()]
        if len(parts) == 2 and parts[1].isdigit() and "Rule" in parts[0]:
            count = int(parts[1])
            rule_summaries.append({"rule": parts[0], "violations": count})

    if not match and rule_summaries:
        total_violations = sum(item["violations"] for item in rule_summaries)

    return {
        "path": str(file_path.resolve()),
        "passed": total_violations == 0,
        "total_violations": total_violations,
        "rule_summaries": rule_summaries,
    }


def preflight_project(project_data: dict[str, Any]) -> dict[str, Any]:
    """Run deterministic Fast-Read preflight checks across open `.PrjPcb` sheets & PCBs."""
    docs = project_mod.list_documents(project_data)
    checks: list[dict[str, str]] = []

    missing_docs = [d["relative_path"] for d in docs if not d["exists"]]
    checks.append(
        {
            "id": "project.documents_exist",
            "status": "PASS" if not missing_docs else "FAIL",
            "detail": (
                f"All {len(docs)} project documents found on disk."
                if not missing_docs
                else f"Missing files on disk: {', '.join(missing_docs)}"
            ),
        }
    )

    sch_paths = [d["resolved_path"] for d in docs if d["kind"] == "schematic" and d["exists"] and d["resolved_path"]]
    if sch_paths:
        bom = schematic_mod.extract_bom(sch_paths)
        unannotated = [w for w in bom["warnings"] if w["issue"] == "unannotated_designator"]
        no_fp = [w for w in bom["warnings"] if w["issue"] == "missing_footprint"]
        checks.append(
            {
                "id": "schematic.designators_annotated",
                "status": "PASS" if not unannotated else "FAIL",
                "detail": (
                    f"All {bom['total_components']} components annotated."
                    if not unannotated
                    else f"{len(unannotated)} unannotated ('?') component(s) found."
                ),
            }
        )
        checks.append(
            {
                "id": "schematic.footprints_assigned",
                "status": "PASS" if not no_fp else "FAIL",
                "detail": (
                    "Every schematic component has an assigned footprint."
                    if not no_fp
                    else f"{len(no_fp)} component(s) missing footprint."
                ),
            }
        )

    pcb_paths = [d["resolved_path"] for d in docs if d["kind"] == "pcb" and d["exists"] and d["resolved_path"]]
    for pcb_path in pcb_paths:
        b_info = pcb_mod.board_info(pcb_path)
        checks.append(
            {
                "id": f"pcb.prototype_envelope.{Path(pcb_path).name}",
                "status": "PASS" if b_info["fits_100x100mm_envelope"] else "WARN",
                "detail": (
                    f"Board {b_info['width_mm']}x{b_info['height_mm']} mm fits <=100x100 mm envelope."
                    if b_info["fits_100x100mm_envelope"]
                    else f"Board {b_info['width_mm']}x{b_info['height_mm']} mm exceeds 100x100 mm prototype envelope."
                ),
            }
        )

    passed = all(c["status"] != "FAIL" for c in checks)
    return {
        "project_name": project_data.get("name", ""),
        "passed": passed,
        "checks": checks,
    }
