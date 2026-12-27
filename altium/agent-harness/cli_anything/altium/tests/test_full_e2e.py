"""End-to-End tests verifying local Altium Designer (AD24 X2.EXE) environment integration."""

from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

import pytest

from cli_anything.altium.tests.ole_builder import pack_altium_blocks, write_ole2_file
from cli_anything.altium.utils import altium_backend


def test_e2e_cli_subprocess_backend_status() -> None:
    """Invoke `python -m cli_anything.altium --json backend status` as a real OS process."""
    proc = subprocess.run(
        [sys.executable, "-m", "cli_anything.altium", "--json", "backend", "status"],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(proc.stdout)
    assert data["fast_read_ole2_ready"] is True
    assert "running_instance_detected" in data


def test_e2e_altium_ad24_executable_detected_on_host() -> None:
    """Verify real Altium Designer (`X2.EXE`) binary detection on the developer host."""
    exe = altium_backend.find_altium_executable()
    if exe is None:
        pytest.fail("Altium Designer X2.EXE not found on host machine for E2E verification.")
    exe_path = Path(exe)
    assert exe_path.is_file()
    assert exe_path.stat().st_size > 100_000


def test_e2e_full_project_bom_and_cpl_pipeline(tmp_path: Path) -> None:
    """Run full multi-command CLI workflow (Project + Preflight + BOM + CPL) via subprocesses."""
    sch = write_ole2_file(
        tmp_path / "SensorNode.SchDoc",
        {
            "FileHeader": pack_altium_blocks(
                [
                    "|HEADER=Protel for Windows - Schematic Capture Binary File Version 5.0|",
                    "|RECORD=1|LIBREFERENCE=BME280|",
                    "|RECORD=34|OWNERINDEX=0|TEXT=U1|",
                    "|RECORD=41|OWNERINDEX=0|NAME=Value|TEXT=BME280|",
                    "|RECORD=41|OWNERINDEX=0|NAME=LCSC|TEXT=C92489|",
                    "|RECORD=45|OWNERINDEX=0|MODELNAME=LGA-8_2.5x2.5mm|MODELTYPE=PCBLIB|",
                ]
            )
        },
    )
    pcb = write_ole2_file(
        tmp_path / "SensorNode.PcbDoc",
        {
            "Board6/Data": pack_altium_blocks(["|VX0=0mm|VY0=0mm|VX1=40mm|VY1=30mm|"]),
            "Components6/Data": pack_altium_blocks(
                ["|SOURCEDESIGNATOR=U1|PATTERN=LGA-8_2.5x2.5mm|LAYER=TOP|X=20mm|Y=15mm|ROTATION=90|"]
            ),
            "Nets6/Data": pack_altium_blocks(["|NAME=GND|", "|NAME=3V3|"]),
            "Rules6/Data": pack_altium_blocks(
                ["|NAME=Clearance|RULEKIND=Clearance|GAP=0.15mm|"], u16_prefix=True
            ),
        },
    )
    prj = tmp_path / "SensorNode.PrjPcb"
    bom_csv = tmp_path / "JLCPCB_BOM.csv"
    cpl_csv = tmp_path / "JLCPCB_CPL.csv"

    subprocess.run(
        [
            sys.executable,
            "-m",
            "cli_anything.altium",
            "--json",
            "project",
            "new",
            "--name",
            "SensorNode",
            "--doc",
            sch.name,
            "--doc",
            pcb.name,
            "-o",
            str(prj),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    preflight_proc = subprocess.run(
        [sys.executable, "-m", "cli_anything.altium", "--json", "-p", str(prj), "verify", "preflight"],
        check=True,
        capture_output=True,
        text=True,
    )
    assert json.loads(preflight_proc.stdout)["passed"] is True

    bom_proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "cli_anything.altium",
            "--json",
            "-p",
            str(prj),
            "bom",
            "export-jlcpcb",
            "-o",
            str(bom_csv),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    assert json.loads(bom_proc.stdout)["exported"] is True
    assert bom_csv.is_file()

    cpl_proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "cli_anything.altium",
            "--json",
            "-p",
            str(prj),
            "export",
            "cpl-jlcpcb",
            "-o",
            str(cpl_csv),
            "--offset",
            "LGA-8=180",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    cpl_result = json.loads(cpl_proc.stdout)
    assert cpl_result["exported"] is True
    assert cpl_result["rotation_corrected_count"] == 1
    with cpl_csv.open("r", encoding="utf-8") as handle:
        rows = list(csv.reader(handle))
    assert rows[0] == ["Designator", "Mid X", "Mid Y", "Layer", "Rotation"]
    assert rows[1] == ["U1", "20.000mm", "15.000mm", "Top", "270"]


def test_e2e_drc_and_gerber_script_bundles_resolve_host_ad24(tmp_path: Path) -> None:
    """Verify Phase 2 `verify drc` and `export gerber` bundle generation binds to host `AD24\\X2.EXE`."""
    pcb = write_ole2_file(
        tmp_path / "Board.PcbDoc",
        {
            "Board6/Data": pack_altium_blocks(["|VX0=0mm|VY0=0mm|VX1=50mm|VY1=50mm|"]),
            "Components6/Data": pack_altium_blocks([]),
            "Nets6/Data": pack_altium_blocks(["|NAME=GND|"]),
            "Rules6/Data": pack_altium_blocks([], u16_prefix=True),
        },
    )
    prj = tmp_path / "Board.PrjPcb"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "cli_anything.altium",
            "--json",
            "project",
            "new",
            "--doc",
            pcb.name,
            "-o",
            str(prj),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    drc_scripts = tmp_path / "drc_bundle"
    drc_proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "cli_anything.altium",
            "--json",
            "-p",
            str(prj),
            "verify",
            "drc",
            "--script-dir",
            str(drc_scripts),
            "--emit-script-only",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    drc_payload = json.loads(drc_proc.stdout)
    assert drc_payload["command_preview"][0].upper().endswith("X2.EXE")
    assert Path(drc_payload["bundle"]["pas_path"]).is_file()

    gerber_scripts = tmp_path / "gerber_bundle"
    gerber_proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "cli_anything.altium",
            "--json",
            "-p",
            str(prj),
            "export",
            "gerber",
            "--script-dir",
            str(gerber_scripts),
            "--emit-script-only",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    gerber_payload = json.loads(gerber_proc.stdout)
    assert Path(gerber_payload["outjob_path"]).is_file()


def test_e2e_zip_gerbers_cli(tmp_path: Path) -> None:
    """Verify `export zip-gerbers` creates a valid archive from Gerber & NC Drill files."""
    fab_dir = tmp_path / "FabOut"
    fab_dir.mkdir()
    (fab_dir / "Board.GTL").write_text("G04 Top Copper*%\nM02*\n", encoding="utf-8")
    (fab_dir / "Board.GBL").write_text("G04 Bottom Copper*%\nM02*\n", encoding="utf-8")
    (fab_dir / "Board.DRL").write_text("M48\n%\nM30\n", encoding="utf-8")
    out_zip = tmp_path / "Gerbers_JLCPCB.zip"

    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "cli_anything.altium",
            "--json",
            "export",
            "zip-gerbers",
            str(fab_dir),
            "-o",
            str(out_zip),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    res = json.loads(proc.stdout)
    assert res["packaged"] is True
    assert res["file_count"] == 3
    assert out_zip.is_file()
