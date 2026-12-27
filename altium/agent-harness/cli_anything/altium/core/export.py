"""Manufacturing exporters: JLCPCB BOM & CPL CSV, OutJob batch runner, and Gerber ZIP packager."""

from __future__ import annotations

import csv
import os
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from cli_anything.altium.core import pcb as pcb_mod
from cli_anything.altium.core import project as project_mod
from cli_anything.altium.utils import altium_backend, delphiscript_gen


GERBER_AND_DRILL_EXTENSIONS = {
    ".gbr",
    ".gtl",
    ".gbl",
    ".gts",
    ".gbs",
    ".gto",
    ".gbo",
    ".gtp",
    ".gbp",
    ".gm1",
    ".gm2",
    ".gm13",
    ".gm15",
    ".gko",
    ".gp1",
    ".gp2",
    ".g1",
    ".g2",
    ".g3",
    ".g4",
    ".gd1",
    ".gg1",
    ".drl",
    ".txt",
    ".ldp",
    ".drr",
    ".extrep",
    ".apr",
    ".rul",
}


def export_jlcpcb_bom_csv(
    bom_data: dict[str, Any], output_path: str | os.PathLike[str]
) -> dict[str, Any]:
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


def _normalize_cpl_layer(raw_layer: str) -> str:
    upper = (raw_layer or "TOP").strip().upper()
    if "BOT" in upper:
        return "Bottom"
    return "Top"


def _apply_rotation_offset(
    footprint_name: str,
    base_deg: float,
    rotation_offsets: dict[str, float] | None,
) -> tuple[float, float]:
    """Return `(adjusted_deg, applied_offset)` matching substring keys in *rotation_offsets*."""
    offset = 0.0
    if rotation_offsets:
        fp_upper = footprint_name.upper()
        for pattern, delta in rotation_offsets.items():
            if pattern.upper() in fp_upper:
                offset = float(delta)
                break
    adjusted = round((base_deg + offset) % 360.0, 2)
    return adjusted, offset


def export_jlcpcb_cpl_csv(
    pcb_path: str | os.PathLike[str],
    output_path: str | os.PathLike[str],
    *,
    rotation_offsets: dict[str, float] | None = None,
    exclude_designators: set[str] | None = None,
) -> dict[str, Any]:
    """Directly extract Pick-and-Place (`CPL_JLCPCB.csv`) from `.PcbDoc` in `<50 ms`.

    Columns: `Designator,Mid X,Mid Y,Layer,Rotation`
    """
    fp_data = pcb_mod.list_footprints(pcb_path)
    excluded = {d.upper() for d in (exclude_designators or set())}
    target = Path(output_path).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)

    placed_count = 0
    corrected_count = 0

    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for fp in fp_data["footprints"]:
            des = fp["designator"]
            if not des or des.upper() in excluded:
                continue
            rot, applied = _apply_rotation_offset(
                fp["footprint"], float(fp["rotation_deg"]), rotation_offsets
            )
            if applied != 0.0:
                corrected_count += 1
            writer.writerow(
                [
                    des,
                    f"{fp['x_mm']:.3f}mm",
                    f"{fp['y_mm']:.3f}mm",
                    _normalize_cpl_layer(fp["layer"]),
                    f"{rot:g}",
                ]
            )
            placed_count += 1

    return {
        "exported": True,
        "format": "jlcpcb-cpl-csv",
        "path": str(target),
        "source_pcb": fp_data["path"],
        "component_count": placed_count,
        "rotation_corrected_count": corrected_count,
        "size_bytes": target.stat().st_size,
    }


def package_fabrication_zip(
    source_dir: str | os.PathLike[str],
    output_zip_path: str | os.PathLike[str],
) -> dict[str, Any]:
    """Bundle Gerber & NC Drill files in *source_dir* into a manufacturing `.zip` archive."""
    src = Path(source_dir).resolve()
    if not src.is_dir():
        raise FileNotFoundError(f"Fabrication output directory not found: {src}")

    matched_files = sorted(
        f
        for f in src.rglob("*")
        if f.is_file() and f.suffix.lower() in GERBER_AND_DRILL_EXTENSIONS
    )
    if not matched_files:
        raise ValueError(f"No Gerber or NC Drill files found inside: {src}")

    zip_target = Path(output_zip_path).resolve()
    zip_target.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(zip_target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for file_item in matched_files:
            archive.write(file_item, arcname=file_item.relative_to(src).as_posix())

    return {
        "packaged": True,
        "zip_path": str(zip_target),
        "file_count": len(matched_files),
        "files": [f.relative_to(src).as_posix() for f in matched_files],
        "size_bytes": zip_target.stat().st_size,
    }


def _resolve_project_pcb_and_outjob(
    prj_file: Path,
    explicit_outjob: str | os.PathLike[str] | None,
) -> tuple[dict[str, Any], Path | None, Path | None]:
    proj = project_mod.load_project(prj_file)
    pcb_docs = project_mod.list_documents(proj, kind="pcb")
    pcb_file: Path | None = None
    for doc in pcb_docs:
        if doc["resolved_path"]:
            pcb_file = Path(doc["resolved_path"])
            if doc["exists"]:
                break

    if explicit_outjob:
        oj_file: Path | None = Path(explicit_outjob).resolve()
    else:
        oj_docs = project_mod.list_documents(proj, kind="outjob")
        oj_file = None
        for doc in oj_docs:
            if doc["exists"] and doc["resolved_path"]:
                oj_file = Path(doc["resolved_path"])
                break
    return proj, pcb_file, oj_file


def run_outjob_export(
    project_path: str | os.PathLike[str],
    *,
    preset: str = "outjob",
    outjob_path: str | os.PathLike[str] | None = None,
    output_folder_rel: str = "Fabrication Outputs",
    zip_output_path: str | os.PathLike[str] | None = None,
    emit_script_dir: str | os.PathLike[str] | None = None,
    emit_script_only: bool = False,
    timeout_sec: float = 180.0,
    auto_close: bool | None = None,
    explicit_exe: str | None = None,
) -> dict[str, Any]:
    """Execute fabrication / PDF exports via Altium `X2.EXE` + `.OutJob` DelphiScript.

    Supported *preset* values:
    - `'outjob'`        : Run an existing `.OutJob` (`GenerateReport` + optional `PublishToPDF`)
    - `'gerber'`        : Auto-generate `.OutJob` for Gerber X2 + NC Drill
    - `'drill'`         : Auto-generate `.OutJob` for NC Drill only
    - `'pickplace'`     : Auto-generate `.OutJob` for Altium native Pick and Place
    - `'pdf-schematic'` : Auto-generate `.OutJob` for Schematic PDF (`PublishToPDF`)
    """
    prj_file = Path(project_path).resolve()
    if not prj_file.is_file():
        raise FileNotFoundError(f"Altium project file not found: {prj_file}")

    _proj, pcb_file, detected_oj = _resolve_project_pcb_and_outjob(prj_file, outjob_path)
    preset_norm = preset.lower().strip()

    effective_close = (
        auto_close if auto_close is not None else (not altium_backend.is_altium_process_running())
    )

    def _prepare_and_run(work_dir: Path) -> dict[str, Any]:
        extra_files: dict[str, str] = {}
        run_gen = True
        run_pdf = False

        if preset_norm == "outjob":
            if detected_oj is None or not detected_oj.is_file():
                raise FileNotFoundError(
                    "No .OutJob file specified or found in project; pass --outjob or use `export gerber`."
                )
            active_oj_path = detected_oj
            parsed_oj = project_mod.parse_outjob(active_oj_path)
            has_print = any(
                "print" in o["type"].lower() or "pdf" in o["name"].lower()
                for o in parsed_oj["outputs"]
                if o["enabled"]
            )
            has_batch = any(
                "print" not in o["type"].lower() for o in parsed_oj["outputs"] if o["enabled"]
            )
            run_gen = has_batch or not has_print
            run_pdf = has_print
        else:
            pcb_name = pcb_file.name if pcb_file else f"{prj_file.stem}.PcbDoc"
            enable_gerber = preset_norm == "gerber"
            enable_drill = preset_norm in {"gerber", "drill"}
            enable_pp = preset_norm == "pickplace"
            enable_pdf = preset_norm == "pdf-schematic"
            if not any([enable_gerber, enable_drill, enable_pp, enable_pdf]):
                raise ValueError(f"Unsupported export preset: {preset}")

            oj_content = delphiscript_gen.generate_standard_outjob(
                pcb_doc_name=pcb_name,
                project_doc_name=prj_file.name,
                output_folder_rel=output_folder_rel,
                enable_gerber=enable_gerber,
                enable_drill=enable_drill,
                enable_pickplace=enable_pp,
                enable_pdf_schematic=enable_pdf,
            )
            oj_filename = f"Auto_{preset_norm.replace('-', '_')}.OutJob"
            extra_files[oj_filename] = oj_content
            active_oj_path = work_dir / oj_filename
            run_gen = not enable_pdf
            run_pdf = enable_pdf

        result_json = work_dir / f"export_{preset_norm}_result.json"
        pas_code = delphiscript_gen.render_outjob_batch_pas(
            str(prj_file),
            str(active_oj_path),
            str(result_json),
            run_generate_files=run_gen,
            run_publish_pdf=run_pdf,
            auto_close=effective_close,
        )
        bundle = delphiscript_gen.write_script_bundle(
            work_dir,
            unit_name="AltiumOutJobBatch.pas",
            proc_name="RunBatchOutJob",
            pas_source=pas_code,
            extra_files=extra_files,
        )

        exe_preview = altium_backend.find_altium_executable(explicit_exe) or "X2.EXE"
        cmd_preview = [
            exe_preview,
            f'-RScriptingSystem:RunScript(ProjectName="{bundle["prjscr_path"]}"|ProcName="AltiumOutJobBatch.pas>RunBatchOutJob")',
        ]

        if emit_script_only:
            return {
                "mode": "script-bundle-only",
                "preset": preset_norm,
                "project_path": str(prj_file),
                "outjob_path": str(active_oj_path),
                "result_json_path": str(result_json),
                "run_generate_files": run_gen,
                "run_publish_pdf": run_pdf,
                "auto_close": effective_close,
                "bundle": bundle,
                "command_preview": cmd_preview,
            }

        raw_res = altium_backend.execute_batch_job(
            bundle["prjscr_path"],
            unit_name=bundle["unit_name"],
            proc_name=bundle["proc_name"],
            result_json_path=result_json,
            timeout_sec=timeout_sec,
            explicit_exe=explicit_exe,
        )
        raw_res["preset"] = preset_norm

        if zip_output_path:
            out_dir_candidate = prj_file.parent / output_folder_rel
            if out_dir_candidate.is_dir():
                raw_res["zip_package"] = package_fabrication_zip(out_dir_candidate, zip_output_path)

        if emit_script_dir is not None:
            raw_res["bundle"] = bundle
        return raw_res

    if emit_script_dir is not None:
        return _prepare_and_run(Path(emit_script_dir).resolve())

    with tempfile.TemporaryDirectory(prefix=f"altium_exp_{preset_norm}_") as tmp:
        return _prepare_and_run(Path(tmp))
