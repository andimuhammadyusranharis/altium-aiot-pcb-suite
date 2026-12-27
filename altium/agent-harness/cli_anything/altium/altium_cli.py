"""cli-anything-altium: Agent-native CLI harness for Altium Designer.

Provides:
- Fast read-only OLE2/ASCII inspection of `.SchDoc` and `.PcbDoc` (`<50 ms`)
- Stateful `.PrjPcb` / `.OutJob` management with undo/redo & file locking
- Direct JLCPCB BOM & Pick-and-Place (CPL) CSV extraction
- Native `X2.EXE` DelphiScript batch bridge for ERC, DRC, Gerber X2, NC Drill & PDF exports
"""

from __future__ import annotations

import json
import os
import shlex
import sys
from pathlib import Path
from typing import Any

import click

from cli_anything.altium import __version__
from cli_anything.altium.core import export as export_mod
from cli_anything.altium.core import pcb as pcb_mod
from cli_anything.altium.core import project as project_mod
from cli_anything.altium.core import schematic as schematic_mod
from cli_anything.altium.core import verify as verify_mod
from cli_anything.altium.core.session import Session
from cli_anything.altium.utils import altium_backend, ole_reader
from cli_anything.altium.utils.repl_skin import ReplSkin


_session: Session | None = None
_json_output = False
_repl_mode = False


def get_session() -> Session:
    global _session
    if _session is None:
        _session = Session()
    return _session


def _same_project_path(session: Session, project_path: str) -> bool:
    return session.project_path == os.path.abspath(project_path)


def _configure_session(session_id: str | None, project_path: str | None) -> None:
    global _session
    if _repl_mode:
        session = get_session()
        if session_id and session.session_id != session_id:
            session.session_id = session_id
        if project_path and not _same_project_path(session, project_path):
            session.open_project(project_path)
        return

    _session = Session(session_id)
    if project_path:
        _session.open_project(project_path)


def output(data: Any, message: str = "") -> None:
    if _json_output:
        click.echo(json.dumps(data, indent=2, default=str))
        return
    if message:
        click.echo(message)
    _pretty(data)


def _pretty(data: Any, indent: int = 0) -> None:
    prefix = "  " * indent
    if isinstance(data, dict):
        for key, value in data.items():
            if isinstance(value, (dict, list)):
                click.echo(f"{prefix}{key}:")
                _pretty(value, indent + 1)
            else:
                click.echo(f"{prefix}{key}: {value}")
    elif isinstance(data, list):
        for index, item in enumerate(data):
            if isinstance(item, dict):
                click.echo(f"{prefix}[{index}]")
                _pretty(item, indent + 1)
            else:
                click.echo(f"{prefix}- {item}")
    else:
        click.echo(f"{prefix}{data}")


def _emit_error(exc: Exception) -> None:
    if _json_output:
        click.echo(
            json.dumps({"error": str(exc), "type": type(exc).__name__}, indent=2),
            err=True,
        )
    else:
        click.echo(f"Error: {exc}", err=True)


def handle_error(func):
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except (FileNotFoundError, FileExistsError, ValueError, RuntimeError, OSError) as exc:
            _emit_error(exc)
            if not _repl_mode:
                sys.exit(1)

    wrapper.__name__ = func.__name__
    wrapper.__doc__ = func.__doc__
    return wrapper


def require_project() -> Session:
    session = get_session()
    if session.project is None or not session.project_path:
        raise RuntimeError("no project is open; pass --project PATH.PrjPcb or run `project open PATH`")
    return session


def _resolve_project_file(explicit_project: str | None = None) -> str:
    if explicit_project:
        return str(Path(explicit_project).resolve())
    session = require_project()
    assert session.project_path is not None
    return session.project_path


def _resolve_schematic_targets(explicit_paths: tuple[str, ...]) -> list[str]:
    if explicit_paths:
        return list(explicit_paths)
    session = require_project()
    assert session.project is not None
    docs = project_mod.list_documents(session.project, kind="schematic")
    resolved = [d["resolved_path"] for d in docs if d["exists"] and d["resolved_path"]]
    if not resolved:
        raise ValueError("No existing .SchDoc files found in open project")
    return resolved


def _resolve_pcb_target(explicit_pcb: str | None) -> str:
    if explicit_pcb:
        return str(Path(explicit_pcb).resolve())
    session = require_project()
    assert session.project is not None
    docs = project_mod.list_documents(session.project, kind="pcb")
    for doc in docs:
        if doc["exists"] and doc["resolved_path"]:
            return str(doc["resolved_path"])
    raise ValueError("No existing .PcbDoc file found in open project; pass PCB_PATH explicitly")


def _parse_rotation_offsets(raw_offsets: tuple[str, ...]) -> dict[str, float]:
    offsets: dict[str, float] = {}
    for item in raw_offsets:
        if "=" not in item:
            raise ValueError(f"Invalid --offset '{item}'; expected PATTERN=DEGREES (e.g. SOT-223=180)")
        pat, deg_str = item.split("=", 1)
        pat = pat.strip()
        if not pat:
            raise ValueError(f"Empty footprint pattern in --offset '{item}'")
        offsets[pat] = float(deg_str.strip())
    return offsets


@click.group(invoke_without_command=True)
@click.option("--json", "json_mode", is_flag=True, help="Output machine-readable JSON.")
@click.option("--project", "-p", "project_path", default=None, help="Open an Altium .PrjPcb file.")
@click.option("--session", "session_id", default=None, help="Session ID to use.")
@click.option("--dry-run", is_flag=True, help="Do not auto-save modified .PrjPcb files.")
@click.pass_context
def cli(
    ctx: click.Context,
    json_mode: bool,
    project_path: str | None,
    session_id: str | None,
    dry_run: bool,
) -> None:
    """Altium Designer CLI harness for .PrjPcb, .SchDoc, .PcbDoc, ERC/DRC, and fabrication exports.

    Run without a subcommand to enter the interactive REPL.
    """
    global _json_output
    _json_output = json_mode
    try:
        _configure_session(session_id, project_path)
    except (FileNotFoundError, ValueError, RuntimeError, OSError) as exc:
        _emit_error(exc)
        sys.exit(1)

    ctx.ensure_object(dict)
    ctx.obj["project_path"] = project_path
    ctx.obj["json"] = json_mode
    ctx.obj["dry_run"] = dry_run

    @ctx.call_on_close
    def _auto_save() -> None:
        if dry_run or _repl_mode:
            return
        session = get_session()
        if session.project is not None and session.is_modified and session.project_path:
            session.save_project()

    if ctx.invoked_subcommand is None:
        ctx.invoke(repl, project_path=None)


@cli.command()
@click.option("--project", "-p", "project_path", default=None, help="Project file to open in REPL.")
@click.pass_context
def repl(ctx: click.Context, project_path: str | None) -> None:
    """Start the interactive stateful REPL."""
    global _repl_mode
    _repl_mode = True
    skin = ReplSkin("altium", version=__version__)
    skin.print_banner()

    session = get_session()
    if project_path:
        try:
            session.open_project(project_path)
        except Exception as exc:
            skin.error(str(exc))

    commands = {
        "project new -o Board.PrjPcb": "Create a new Altium .PrjPcb project",
        "project open Board.PrjPcb": "Open an existing .PrjPcb project",
        "project info": "Inspect open project documents & parameters",
        "project save": "Save modified .PrjPcb to disk",
        "project outjob Release.OutJob": "Inspect an Altium .OutJob configuration",
        "schematic inspect Sheet.SchDoc": "Summarize schematic components, wires, and nets",
        "schematic list-components Sheet.SchDoc": "List schematic components, footprints & LCSC IDs",
        "schematic list-nets Sheet.SchDoc": "List power rails and signal net labels",
        "pcb board-info Layout.PcbDoc": "Inspect PCB dimensions (mm), layers & 100x100 envelope",
        "pcb list-footprints Layout.PcbDoc": "List placed footprints, coordinates & hand-solder check",
        "pcb list-rules Layout.PcbDoc": "List PCB design rules (clearance, width, etc.)",
        "bom extract": "Aggregate BOM & sourcing warnings from schematics",
        "bom export-jlcpcb -o BOM.csv": "Export consolidated BOM in 4-column JLCPCB CSV format",
        "export cpl-jlcpcb -o CPL.csv": "Direct (<50ms) JLCPCB Pick-and-Place CPL CSV export",
        "export gerber --zip Gerbers.zip": "Batch export Gerber X2 + NC Drill via X2.EXE",
        "export pdf-schematic": "Batch export Schematic PDF via X2.EXE OutJob",
        "verify preflight": "Run Fast-Read DFM & annotation preflight checks",
        "verify erc / verify drc": "Run native Altium ERC compile or PCB DRC via X2.EXE",
        "session undo / redo": "Undo or redo .PrjPcb mutations",
        "backend status": "Check local Altium Designer (X2.EXE) & running instance",
        "help": "Show this help",
        "quit / exit": "Exit REPL",
    }
    pt_session = skin.create_prompt_session()
    while True:
        try:
            line = skin.get_input(pt_session, project_name=session.name, modified=session.is_modified)
        except (EOFError, KeyboardInterrupt):
            break
        if not line:
            continue
        if line.lower() in {"quit", "exit", "q"}:
            if session.is_modified:
                skin.warning("Unsaved .PrjPcb changes. Run `project save` before exiting.")
            break
        if line.lower() in {"help", "h", "?"}:
            skin.help(commands)
            continue
        try:
            args = shlex.split(line)
            if ctx.obj and ctx.obj.get("json") and "--json" not in args:
                args = ["--json"] + args
            cli.main(args=args, standalone_mode=False)
        except SystemExit:
            pass
        except Exception as exc:
            skin.error(str(exc))
    skin.print_goodbye()
    _repl_mode = False


# ── Project command group ─────────────────────────────────────────────


@cli.group()
def project() -> None:
    """Manage and inspect Altium `.PrjPcb` and `.OutJob` files."""


@project.command("new")
@click.option("--name", "-n", default="AIoT_Board", help="Logical project name.")
@click.option("--output-dir", default="Project Outputs", help="Default Altium output directory.")
@click.option("--doc", "documents", multiple=True, help="Initial relative document path(s) to register.")
@click.option("--output", "-o", "output_path", required=True, help="Output .PrjPcb path.")
@handle_error
def project_new(name: str, output_dir: str, documents: tuple[str, ...], output_path: str) -> None:
    """Create a new Altium `.PrjPcb` project file."""
    proj = project_mod.create_project(name=name, output_dir=output_dir, documents=list(documents))
    session = get_session()
    session.set_project(proj, output_path)
    saved = session.save_project(output_path)
    saved.update(project_mod.project_info(proj))
    output(saved, f"Created Altium project: {saved['path']}")


@project.command("open")
@click.argument("path")
@handle_error
def project_open(path: str) -> None:
    """Open an existing `.PrjPcb` into the active session."""
    session = get_session()
    session.open_project(path)
    assert session.project is not None
    info = project_mod.project_info(session.project)
    info["project_path"] = session.project_path
    output(info, f"Opened project: {session.project_path}")


@project.command("info")
@handle_error
def project_info_cmd() -> None:
    """Show document hierarchy and project parameters for the open `.PrjPcb`."""
    session = require_project()
    assert session.project is not None
    info = project_mod.project_info(session.project)
    info["project_path"] = session.project_path
    output(info)


@project.command("documents")
@click.option("--kind", default=None, help="Filter by kind (`schematic`, `pcb`, `outjob`).")
@handle_error
def project_documents(kind: str | None) -> None:
    """List documents registered in the open `.PrjPcb`."""
    session = require_project()
    assert session.project is not None
    docs = project_mod.list_documents(session.project, kind=kind)
    output({"count": len(docs), "documents": docs})


@project.command("add-document")
@click.argument("relative_path")
@handle_error
def project_add_document(relative_path: str) -> None:
    """Register a `.SchDoc`, `.PcbDoc`, or `.OutJob` in the open `.PrjPcb`."""
    session = require_project()
    assert session.project is not None
    session.checkpoint()
    added = project_mod.add_document(session.project, relative_path)
    output(added, f"Registered document: {relative_path}")


@project.command("remove-document")
@click.argument("relative_path")
@handle_error
def project_remove_document(relative_path: str) -> None:
    """Unregister a document from the open `.PrjPcb`."""
    session = require_project()
    assert session.project is not None
    session.checkpoint()
    removed = project_mod.remove_document(session.project, relative_path)
    if not removed:
        raise ValueError(f"Document not found in project: {relative_path}")
    output({"removed": True, "relative_path": relative_path})


@project.command("set-param")
@click.argument("name")
@click.argument("value")
@handle_error
def project_set_param(name: str, value: str) -> None:
    """Create or update a project-level parameter (`[ParameterN]`)."""
    session = require_project()
    assert session.project is not None
    session.checkpoint()
    res = project_mod.set_parameter(session.project, name, value)
    output(res, f"Set parameter {name}={value}")


@project.command("save")
@click.option("--output", "-o", "output_path", default=None, help="Optional alternate .PrjPcb path.")
@handle_error
def project_save(output_path: str | None) -> None:
    """Save the open `.PrjPcb` to disk."""
    session = require_project()
    res = session.save_project(output_path)
    output(res, f"Saved project: {res['path']}")


@project.command("outjob")
@click.argument("path")
@handle_error
def project_outjob(path: str) -> None:
    """Inspect configured fabrication and assembly outputs inside an `.OutJob` file."""
    output(project_mod.parse_outjob(path))


# ── Schematic command group ───────────────────────────────────────────


@cli.group()
def schematic() -> None:
    """Fast-Read inspection of Altium `.SchDoc` (OLE2 binary & ASCII) sheets."""


@schematic.command("inspect")
@click.argument("path")
@handle_error
def schematic_inspect(path: str) -> None:
    """Summarize `.SchDoc` counts, power rails, signal nets, and sheet parameters."""
    output(schematic_mod.inspect_schematic(path))


@schematic.command("list-components")
@click.argument("path")
@click.option("--pins", is_flag=True, help="Include per-component pin list.")
@handle_error
def schematic_components(path: str, pins: bool) -> None:
    """List components, footprints, values, and LCSC/MPN IDs in a `.SchDoc`."""
    output(schematic_mod.list_components(path, include_pins=pins))


@schematic.command("list-nets")
@click.argument("path")
@handle_error
def schematic_nets(path: str) -> None:
    """List named power rails and signal net labels in a `.SchDoc`."""
    output(schematic_mod.list_nets(path))


@schematic.command("container")
@click.argument("path")
@handle_error
def schematic_container(path: str) -> None:
    """Inspect OLE2 vs ASCII container metadata and stream directory of a `.SchDoc`."""
    output(ole_reader.inspect_container(path))


# ── PCB command group ─────────────────────────────────────────────────


@cli.group()
def pcb() -> None:
    """Fast-Read inspection of Altium `.PcbDoc` (OLE2 binary & ASCII) layouts."""


@pcb.command("board-info")
@click.argument("path")
@handle_error
def pcb_board_info(path: str) -> None:
    """Inspect board dimensions (mm), copper layers, counts, and 100x100mm envelope."""
    output(pcb_mod.board_info(path))


@pcb.command("list-footprints")
@click.argument("path")
@handle_error
def pcb_list_footprints(path: str) -> None:
    """List placed PCB footprints, X/Y coordinates (mm), side, rotation, and <0603 warnings."""
    output(pcb_mod.list_footprints(path))


@pcb.command("list-nets")
@click.argument("path")
@handle_error
def pcb_list_nets(path: str) -> None:
    """List all PCB nets stored in `Nets6/Data`."""
    output(pcb_mod.list_pcb_nets(path))


@pcb.command("list-rules")
@click.argument("path")
@handle_error
def pcb_list_rules(path: str) -> None:
    """List PCB design rules stored in `Rules6/Data`."""
    output(pcb_mod.list_rules(path))


@pcb.command("container")
@click.argument("path")
@handle_error
def pcb_container(path: str) -> None:
    """Inspect OLE2 vs ASCII container metadata and streams of a `.PcbDoc`."""
    output(ole_reader.inspect_container(path))


# ── BOM command group ─────────────────────────────────────────────────


@cli.group()
def bom() -> None:
    """Extract and export consolidated Bills of Materials (BOM)."""


@bom.command("extract")
@click.argument("schematics", nargs=-1)
@handle_error
def bom_extract(schematics: tuple[str, ...]) -> None:
    """Extract consolidated BOM and sourcing warnings from `.SchDoc` files or open `.PrjPcb`."""
    targets = _resolve_schematic_targets(schematics)
    output(schematic_mod.extract_bom(targets))


@bom.command("export-jlcpcb")
@click.option("--output", "-o", "output_path", required=True, help="Output JLCPCB BOM CSV file path.")
@click.argument("schematics", nargs=-1)
@handle_error
def bom_export_jlcpcb(output_path: str, schematics: tuple[str, ...]) -> None:
    """Export 4-column JLCPCB BOM CSV (`Comment,Designator,Footprint,LCSC Part #`)."""
    targets = _resolve_schematic_targets(schematics)
    bom_data = schematic_mod.extract_bom(targets)
    res = export_mod.export_jlcpcb_bom_csv(bom_data, output_path)
    res["warning_count"] = bom_data["warning_count"]
    output(res, f"Exported JLCPCB BOM CSV: {res['path']}")


# ── Verify command group (Phase 1 Preflight + Phase 2 Native ERC/DRC) ─


@cli.group()
def verify() -> None:
    """Preflight DFM checks, native `X2.EXE` ERC/DRC batch runner, and `.rpt` parser."""


@verify.command("preflight")
@handle_error
def verify_preflight() -> None:
    """Run deterministic Fast-Read preflight audit across the open `.PrjPcb`."""
    session = require_project()
    assert session.project is not None
    output(verify_mod.preflight_project(session.project))


@verify.command("parse-drc")
@click.argument("report_path")
@handle_error
def verify_parse_drc(report_path: str) -> None:
    """Parse an Altium Designer `.rpt` Design Rule Check report into JSON."""
    output(verify_mod.parse_drc_report(report_path))


@verify.command("erc")
@click.argument("project_file", required=False)
@click.option("--script-dir", default=None, help="Directory to persist generated .PrjScr & .pas files.")
@click.option("--emit-script-only", is_flag=True, help="Generate DelphiScript bundle without launching X2.EXE.")
@click.option("--timeout", type=float, default=120.0, help="Timeout in seconds for X2.EXE batch completion.")
@click.option("--auto-close/--keep-open", default=None, help="Close Altium on exit (defaults to auto-detect).")
@click.option("--exe", "explicit_exe", default=None, help="Optional explicit path to X2.EXE.")
@handle_error
def verify_erc_cmd(
    project_file: str | None,
    script_dir: str | None,
    emit_script_only: bool,
    timeout: float,
    auto_close: bool | None,
    explicit_exe: str | None,
) -> None:
    """Compile `.PrjPcb` via `X2.EXE` DelphiScript (`DM_Compile`) and report ERC errors/warnings."""
    prj_target = _resolve_project_file(project_file)
    res = verify_mod.run_erc(
        prj_target,
        emit_script_dir=script_dir,
        emit_script_only=emit_script_only,
        timeout_sec=timeout,
        auto_close=auto_close,
        explicit_exe=explicit_exe,
    )
    output(res)


@verify.command("drc")
@click.argument("project_file", required=False)
@click.option("--pcb", "pcb_file", default=None, help="Optional explicit .PcbDoc path.")
@click.option("--script-dir", default=None, help="Directory to persist generated .PrjScr & .pas files.")
@click.option("--emit-script-only", is_flag=True, help="Generate DelphiScript bundle without launching X2.EXE.")
@click.option("--timeout", type=float, default=180.0, help="Timeout in seconds for X2.EXE batch completion.")
@click.option("--auto-close/--keep-open", default=None, help="Close Altium on exit (defaults to auto-detect).")
@click.option("--exe", "explicit_exe", default=None, help="Optional explicit path to X2.EXE.")
@handle_error
def verify_drc_cmd(
    project_file: str | None,
    pcb_file: str | None,
    script_dir: str | None,
    emit_script_only: bool,
    timeout: float,
    auto_close: bool | None,
    explicit_exe: str | None,
) -> None:
    """Run PCB Design Rule Check (`PCB:RunDesignRuleCheck`) via `X2.EXE` DelphiScript."""
    prj_target = _resolve_project_file(project_file)
    res = verify_mod.run_drc(
        prj_target,
        pcb_path=pcb_file,
        emit_script_dir=script_dir,
        emit_script_only=emit_script_only,
        timeout_sec=timeout,
        auto_close=auto_close,
        explicit_exe=explicit_exe,
    )
    output(res)


# ── Export command group (Phase 2 Manufacturing & PDF Exporters) ──────


@cli.group()
def export() -> None:
    """Export JLCPCB CPL Pick-and-Place, Gerber X2, NC Drill, OutJob batches, and Schematic PDFs."""


@export.command("cpl-jlcpcb")
@click.argument("pcb_file", required=False)
@click.option("--output", "-o", "output_path", required=True, help="Output JLCPCB CPL CSV file path.")
@click.option(
    "--offset",
    "offsets",
    multiple=True,
    help="Footprint rotation correction `PATTERN=DEG` (repeatable, e.g. `--offset SOT-223=180`).",
)
@click.option(
    "--exclude",
    "excluded",
    multiple=True,
    help="Designator(s) to exclude from CPL (repeatable, e.g. `--exclude TP1`).",
)
@handle_error
def export_cpl_jlcpcb_cmd(
    pcb_file: str | None,
    output_path: str,
    offsets: tuple[str, ...],
    excluded: tuple[str, ...],
) -> None:
    """Directly export 5-column JLCPCB Pick-and-Place CPL CSV from `.PcbDoc` (`<50 ms`, no GUI)."""
    pcb_target = _resolve_pcb_target(pcb_file)
    rot_map = _parse_rotation_offsets(offsets)
    res = export_mod.export_jlcpcb_cpl_csv(
        pcb_target,
        output_path,
        rotation_offsets=rot_map or None,
        exclude_designators=set(excluded) if excluded else None,
    )
    output(res, f"Exported JLCPCB CPL CSV: {res['path']}")


@export.command("zip-gerbers")
@click.argument("source_dir")
@click.option("--output", "-o", "output_zip", required=True, help="Output .zip archive path.")
@handle_error
def export_zip_gerbers_cmd(source_dir: str, output_zip: str) -> None:
    """Package Gerber & NC Drill outputs inside SOURCE_DIR into a manufacturing `.zip`."""
    res = export_mod.package_fabrication_zip(source_dir, output_zip)
    output(res, f"Packaged fabrication ZIP: {res['zip_path']}")


def _register_outjob_preset_command(cmd_name: str, preset_key: str, help_text: str) -> None:
    @export.command(cmd_name, help=help_text)
    @click.argument("project_file", required=False)
    @click.option("--outjob", "outjob_file", default=None, help="Explicit .OutJob path (for `outjob` preset).")
    @click.option("--output-folder", default="Fabrication Outputs", help="Relative output folder inside project.")
    @click.option("--zip", "zip_path", default=None, help="Optional .zip path to bundle generated Gerbers/Drills.")
    @click.option("--script-dir", default=None, help="Directory to persist generated .PrjScr, .pas & .OutJob.")
    @click.option("--emit-script-only", is_flag=True, help="Generate DelphiScript/OutJob bundle without launching X2.EXE.")
    @click.option("--timeout", type=float, default=180.0, help="Timeout in seconds for X2.EXE batch completion.")
    @click.option("--auto-close/--keep-open", default=None, help="Close Altium on exit (defaults to auto-detect).")
    @click.option("--exe", "explicit_exe", default=None, help="Optional explicit path to X2.EXE.")
    @handle_error
    def _preset_cmd(
        project_file: str | None,
        outjob_file: str | None,
        output_folder: str,
        zip_path: str | None,
        script_dir: str | None,
        emit_script_only: bool,
        timeout: float,
        auto_close: bool | None,
        explicit_exe: str | None,
    ) -> None:
        prj_target = _resolve_project_file(project_file)
        res = export_mod.run_outjob_export(
            prj_target,
            preset=preset_key,
            outjob_path=outjob_file,
            output_folder_rel=output_folder,
            zip_output_path=zip_path,
            emit_script_dir=script_dir,
            emit_script_only=emit_script_only,
            timeout_sec=timeout,
            auto_close=auto_close,
            explicit_exe=explicit_exe,
        )
        output(res)


_register_outjob_preset_command(
    "outjob",
    "outjob",
    "Execute an existing Altium `.OutJob` file via `X2.EXE` batch DelphiScript.",
)
_register_outjob_preset_command(
    "gerber",
    "gerber",
    "Auto-configure `.OutJob` and batch export Gerber X2 + NC Drill via `X2.EXE`.",
)
_register_outjob_preset_command(
    "drill",
    "drill",
    "Auto-configure `.OutJob` and batch export NC Drill files via `X2.EXE`.",
)
_register_outjob_preset_command(
    "pickplace",
    "pickplace",
    "Auto-configure `.OutJob` and batch export native Altium Pick-and-Place via `X2.EXE`.",
)
_register_outjob_preset_command(
    "pdf-schematic",
    "pdf-schematic",
    "Auto-configure `.OutJob` and publish Schematic Prints to PDF via `X2.EXE`.",
)


# ── Session command group ─────────────────────────────────────────────


@cli.group("session")
def session_group() -> None:
    """Inspect session status and undo/redo `.PrjPcb` edits."""


@session_group.command("status")
@handle_error
def session_status() -> None:
    """Show active session ID, open project, and undo/redo stack depth."""
    output(get_session().status())


@session_group.command("undo")
@handle_error
def session_undo() -> None:
    """Undo the last `.PrjPcb` modification in the active session."""
    undone = get_session().undo()
    output({"undone": undone, "status": get_session().status()})


@session_group.command("redo")
@handle_error
def session_redo() -> None:
    """Redo the last undone `.PrjPcb` modification in the active session."""
    redone = get_session().redo()
    output({"redone": redone, "status": get_session().status()})


@session_group.command("save-state")
@handle_error
def session_save_state() -> None:
    """Persist session metadata atomically to `~/.altium-cli/sessions/`."""
    saved_path = get_session().save_state()
    output({"saved": True, "session_file": saved_path})


# ── Backend command group ─────────────────────────────────────────────


@cli.group()
def backend() -> None:
    """Inspect local Altium Designer (`X2.EXE`) engine availability."""


@backend.command("status")
@click.option("--exe", "explicit_exe", default=None, help="Optional explicit path to X2.EXE.")
@handle_error
def backend_status_cmd(explicit_exe: str | None) -> None:
    """Check whether Altium Designer (`X2.EXE`) is installed and running."""
    output(altium_backend.backend_status(explicit_exe))


def main() -> None:
    cli()


if __name__ == "__main__":
    main()
