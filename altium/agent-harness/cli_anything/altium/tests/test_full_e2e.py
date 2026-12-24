"""End-to-End tests verifying local Altium Designer (AD24 X2.EXE) environment integration."""

from __future__ import annotations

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


def test_e2e_altium_ad24_executable_detected_on_host() -> None:
    """Verify real Altium Designer (`X2.EXE`) binary detection on the developer host."""
    exe = altium_backend.find_altium_executable()
    if exe is None:
        pytest.fail("Altium Designer X2.EXE not found on host machine for E2E verification.")
    exe_path = Path(exe)
    assert exe_path.is_file()
    assert exe_path.stat().st_size > 100_000


def test_e2e_full_project_creation_and_bom_pipeline(tmp_path: Path) -> None:
    """Run full multi-command CLI workflow via real subprocesses."""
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
                ["|SOURCEDESIGNATOR=U1|PATTERN=LGA-8_2.5x2.5mm|LAYER=TOP|X=20mm|Y=15mm|"]
            ),
            "Nets6/Data": pack_altium_blocks(["|NAME=GND|", "|NAME=3V3|"]),
            "Rules6/Data": pack_altium_blocks(
                ["|NAME=Clearance|RULEKIND=Clearance|GAP=0.15mm|"], u16_prefix=True
            ),
        },
    )
    prj = tmp_path / "SensorNode.PrjPcb"
    bom_csv = tmp_path / "JLCPCB_BOM.csv"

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
    bom_result = json.loads(bom_proc.stdout)
    assert bom_result["exported"] is True
    assert bom_csv.is_file()
    print(f"\n  JLCPCB BOM CSV: {bom_csv} ({bom_csv.stat().st_size:,} bytes)")
