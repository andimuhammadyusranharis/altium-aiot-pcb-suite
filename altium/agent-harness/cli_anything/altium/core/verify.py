"""Altium ERC/DRC batch verification, `.rpt` report parser, and Fast-Read preflight."""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path
from typing import Any

from cli_anything.altium.core import pcb as pcb_mod
from cli_anything.altium.core import project as project_mod
from cli_anything.altium.core import schematic as schematic_mod
from cli_anything.altium.utils import altium_backend, delphiscript_gen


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


def classify_erc_messages(messages: list[dict[str, Any]]) -> dict[str, Any]:
    """Categorize Altium Messages Panel items into errors, warnings, and info."""
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    infos: list[dict[str, Any]] = []

    for msg in messages:
        cls_raw = str(msg.get("class", "")).lower()
        if "fatal" in cls_raw or "error" in cls_raw:
            errors.append(msg)
        elif "warn" in cls_raw:
            warnings.append(msg)
        else:
            infos.append(msg)

    return {
        "error_count": len(errors),
        "warning_count": len(warnings),
        "info_count": len(infos),
        "errors": errors,
        "warnings": warnings,
    }


def _resolve_pcb_from_project(project_path: Path) -> Path:
    proj = project_mod.load_project(project_path)
    pcb_docs = project_mod.list_documents(proj, kind="pcb")
    for doc in pcb_docs:
        if doc["exists"] and doc["resolved_path"]:
            return Path(doc["resolved_path"])
    if pcb_docs and pcb_docs[0]["resolved_path"]:
        return Path(pcb_docs[0]["resolved_path"])
    raise ValueError(f"No .PcbDoc registered in project: {project_path}")


def _preview_command(prjscr_path: str, unit_name: str, proc_name: str, explicit_exe: str | None) -> list[str]:
    exe = altium_backend.find_altium_executable(explicit_exe) or "X2.EXE"
    clean_unit = unit_name if unit_name.lower().endswith(".pas") else f"{unit_name}.pas"
    arg = f'-RScriptingSystem:RunScript(ProjectName="{prjscr_path}"|ProcName="{clean_unit}>{proc_name}")'
    return [exe, arg]


def run_erc(
    project_path: str | os.PathLike[str],
    *,
    emit_script_dir: str | os.PathLike[str] | None = None,
    emit_script_only: bool = False,
    timeout_sec: float = 120.0,
    auto_close: bool | None = None,
    explicit_exe: str | None = None,
) -> dict[str, Any]:
    """Compile `.PrjPcb` via `X2.EXE` DelphiScript (`RunBatchERC`) and collect ERC diagnostics."""
    prj_file = Path(project_path).resolve()
    if not prj_file.is_file():
        raise FileNotFoundError(f"Altium project file not found: {prj_file}")

    effective_close = (
        auto_close if auto_close is not None else (not altium_backend.is_altium_process_running())
    )

    def _prepare_and_run(work_dir: Path) -> dict[str, Any]:
        result_json = work_dir / "erc_result.json"
        pas_code = delphiscript_gen.render_erc_compile_pas(
            str(prj_file),
            str(result_json),
            auto_close=effective_close,
        )
        bundle = delphiscript_gen.write_script_bundle(
            work_dir,
            unit_name="AltiumErcBatch.pas",
            proc_name="RunBatchERC",
            pas_source=pas_code,
        )
        if emit_script_only:
            return {
                "mode": "script-bundle-only",
                "job": "erc",
                "project_path": str(prj_file),
                "result_json_path": str(result_json),
                "auto_close": effective_close,
                "bundle": bundle,
                "command_preview": _preview_command(
                    bundle["prjscr_path"], bundle["unit_name"], bundle["proc_name"], explicit_exe
                ),
            }

        raw_res = altium_backend.execute_batch_job(
            bundle["prjscr_path"],
            unit_name=bundle["unit_name"],
            proc_name=bundle["proc_name"],
            result_json_path=result_json,
            timeout_sec=timeout_sec,
            explicit_exe=explicit_exe,
        )
        summary = classify_erc_messages(raw_res.get("messages", []))
        raw_res.update(summary)
        raw_res["passed"] = bool(raw_res.get("compiled", False)) and summary["error_count"] == 0
        if emit_script_dir is not None:
            raw_res["bundle"] = bundle
        return raw_res

    if emit_script_dir is not None:
        return _prepare_and_run(Path(emit_script_dir).resolve())

    with tempfile.TemporaryDirectory(prefix="altium_erc_") as tmp:
        return _prepare_and_run(Path(tmp))


def run_drc(
    project_path: str | os.PathLike[str],
    pcb_path: str | os.PathLike[str] | None = None,
    *,
    emit_script_dir: str | os.PathLike[str] | None = None,
    emit_script_only: bool = False,
    timeout_sec: float = 180.0,
    auto_close: bool | None = None,
    explicit_exe: str | None = None,
) -> dict[str, Any]:
    """Execute `PCB:RunDesignRuleCheck` via `X2.EXE` DelphiScript (`RunBatchDRC`)."""
    prj_file = Path(project_path).resolve()
    if not prj_file.is_file():
        raise FileNotFoundError(f"Altium project file not found: {prj_file}")

    resolved_pcb = Path(pcb_path).resolve() if pcb_path else _resolve_pcb_from_project(prj_file)
    if not resolved_pcb.is_file():
        raise FileNotFoundError(f"PCB document not found: {resolved_pcb}")

    effective_close = (
        auto_close if auto_close is not None else (not altium_backend.is_altium_process_running())
    )

    def _prepare_and_run(work_dir: Path) -> dict[str, Any]:
        result_json = work_dir / "drc_result.json"
        pas_code = delphiscript_gen.render_drc_batch_pas(
            str(result_json),
            project_path=str(prj_file),
            pcb_path=str(resolved_pcb),
            auto_close=effective_close,
        )
        bundle = delphiscript_gen.write_script_bundle(
            work_dir,
            unit_name="AltiumDrcBatch.pas",
            proc_name="RunBatchDRC",
            pas_source=pas_code,
        )
        if emit_script_only:
            return {
                "mode": "script-bundle-only",
                "job": "drc",
                "project_path": str(prj_file),
                "pcb_path": str(resolved_pcb),
                "result_json_path": str(result_json),
                "auto_close": effective_close,
                "bundle": bundle,
                "command_preview": _preview_command(
                    bundle["prjscr_path"], bundle["unit_name"], bundle["proc_name"], explicit_exe
                ),
            }

        raw_res = altium_backend.execute_batch_job(
            bundle["prjscr_path"],
            unit_name=bundle["unit_name"],
            proc_name=bundle["proc_name"],
            result_json_path=result_json,
            timeout_sec=timeout_sec,
            explicit_exe=explicit_exe,
        )
        # Attach parsed `.rpt` rule breakdown if Altium emitted a report file alongside the project
        rpt_candidates = list(prj_file.parent.rglob(f"*{resolved_pcb.stem}*.rpt"))
        if rpt_candidates:
            newest_rpt = max(rpt_candidates, key=lambda p: p.stat().st_mtime)
            rpt_parsed = parse_drc_report(newest_rpt)
            raw_res["report_file"] = rpt_parsed["path"]
            raw_res["rule_summaries"] = rpt_parsed["rule_summaries"]
        if emit_script_dir is not None:
            raw_res["bundle"] = bundle
        return raw_res

    if emit_script_dir is not None:
        return _prepare_and_run(Path(emit_script_dir).resolve())

    with tempfile.TemporaryDirectory(prefix="altium_drc_") as tmp:
        return _prepare_and_run(Path(tmp))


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

    sch_paths = [
        d["resolved_path"]
        for d in docs
        if d["kind"] == "schematic" and d["exists"] and d["resolved_path"]
    ]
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

    pcb_paths = [
        d["resolved_path"] for d in docs if d["kind"] == "pcb" and d["exists"] and d["resolved_path"]
    ]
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
