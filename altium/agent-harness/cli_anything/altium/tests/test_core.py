"""Unit and CLI integration tests for cli-anything-altium (Phase 1 MVP).

Runs 100% standalone on any OS without requiring an Altium Designer license.
Tests both authentic MS-CFB v3 OLE2 Compound Binary documents and ASCII files.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import olefile
import pytest
from click.testing import CliRunner

from cli_anything.altium.altium_cli import cli
from cli_anything.altium.core import export as export_mod
from cli_anything.altium.core import pcb as pcb_mod
from cli_anything.altium.core import project as project_mod
from cli_anything.altium.core import schematic as schematic_mod
from cli_anything.altium.core import verify as verify_mod
from cli_anything.altium.core.session import Session
from cli_anything.altium.tests.ole_builder import pack_altium_blocks, write_ole2_file
from cli_anything.altium.utils import altium_backend, delphiscript_gen, ole_reader


# ── Shared Fixtures ───────────────────────────────────────────────────


@pytest.fixture()
def sample_ole_schdoc(tmp_path: Path) -> Path:
    """Create a spec-compliant OLE2 binary `.SchDoc` simulating an ESP32-S3 + sensor sheet."""
    records = [
        "|HEADER=Protel for Windows - Schematic Capture Binary File Version 5.0|WEIGHT=15|",
        # idx 0: U1 ESP32-S3
        "|RECORD=1|LIBREFERENCE=ESP32-S3-WROOM-1|COMPONENTDESCRIPTION=WiFi BLE MCU|CURRENTPARTID=1|",
        # idx 1: Designator U1
        "|RECORD=34|OWNERINDEX=0|NAME=Designator|TEXT=U1|",
        # idx 2: Value/Comment
        "|RECORD=41|OWNERINDEX=0|NAME=Comment|TEXT=ESP32-S3-WROOM-1|",
        # idx 3: LCSC Part
        "|RECORD=41|OWNERINDEX=0|NAME=LCSC|TEXT=C2913202|",
        # idx 4..5: Pins on U1
        "|RECORD=2|OWNERINDEX=0|DESIGNATOR=1|NAME=GND|ELECTRICAL=7|",
        "|RECORD=2|OWNERINDEX=0|DESIGNATOR=2|NAME=3V3|ELECTRICAL=7|",
        # idx 6..7: Implementation list + Footprint for U1
        "|RECORD=44|OWNERINDEX=0|",
        "|RECORD=45|OWNERINDEX=6|MODELNAME=MODULE_ESP32-S3-WROOM-1|MODELTYPE=PCBLIB|ISCURRENT=T|",
        # idx 8: C1 Decoupling capacitor
        "|RECORD=1|LIBREFERENCE=Cap|COMPONENTDESCRIPTION=100nF X7R|CURRENTPARTID=1|",
        "|RECORD=34|OWNERINDEX=8|NAME=Designator|TEXT=C1|",
        "|RECORD=41|OWNERINDEX=8|NAME=Value|TEXT=100nF|",
        "|RECORD=41|OWNERINDEX=8|NAME=LCSC|TEXT=C14663|",
        "|RECORD=44|OWNERINDEX=8|",
        "|RECORD=45|OWNERINDEX=12|MODELNAME=C_0603_1608Metric|MODELTYPE=PCBLIB|ISCURRENT=T|",
        # Power ports & signal net labels & wires
        "|RECORD=17|TEXT=GND|STYLE=2|",
        "|RECORD=17|TEXT=+3V3|STYLE=1|",
        "|RECORD=25|TEXT=I2C_SDA|",
        "|RECORD=25|TEXT=I2C_SCL|",
        "|RECORD=27|LOCATIONCOUNT=2|X1=100|Y1=100|X2=200|Y2=100|",
        "|RECORD=41|OWNERINDEX=-1|NAME=Author|TEXT=Yusran|",
    ]
    sch_path = tmp_path / "MCU_ESP32.SchDoc"
    return write_ole2_file(sch_path, {"FileHeader": pack_altium_blocks(records)})


@pytest.fixture()
def sample_ole_pcbdoc(tmp_path: Path) -> Path:
    """Create a spec-compliant OLE2 binary `.PcbDoc` with Board6, Components6, Nets6, Rules6."""
    board_blocks = pack_altium_blocks(
        [
            "|VX0=0mm|VY0=0mm|VX1=60mm|VY1=45mm|V9_STACK_LAYER1_NAME=Top Layer|V9_STACK_LAYER2_NAME=Bottom Layer|"
        ]
    )
    comp_blocks = pack_altium_blocks(
        [
            "|SOURCEDESIGNATOR=U1|PATTERN=MODULE_ESP32-S3-WROOM-1|COMMENT=ESP32-S3|LAYER=TOP|X=25mm|Y=22.5mm|ROTATION=90|",
            "|SOURCEDESIGNATOR=C1|PATTERN=C_0603_1608Metric|COMMENT=100nF|LAYER=TOP|X=12mm|Y=18mm|ROTATION=0|",
            "|SOURCEDESIGNATOR=R9|PATTERN=R_0402_1005Metric|COMMENT=10k|LAYER=BOTTOM|X=15mm|Y=10mm|ROTATION=180|",
        ]
    )
    net_blocks = pack_altium_blocks(
        [
            "|NAME=GND|",
            "|NAME=+3V3|",
            "|NAME=I2C_SDA|",
            "|NAME=I2C_SCL|",
        ]
    )
    rule_blocks = pack_altium_blocks(
        [
            "|NAME=Clearance_Default|RULEKIND=Clearance|ENABLED=TRUE|GAP=6mil|SCOPE1EXPRESSION=All|SCOPE2EXPRESSION=All|",
            "|NAME=Width_Power|RULEKIND=Width|ENABLED=TRUE|MINLIMIT=0.25mm|PREFEREDLIMIT=0.5mm|MAXLIMIT=1.5mm|SCOPE1EXPRESSION=InNet('+3V3')|",
        ],
        u16_prefix=True,
    )
    pcb_path = tmp_path / "ESP32_Sensor.PcbDoc"
    return write_ole2_file(
        pcb_path,
        {
            "Board6/Data": board_blocks,
            "Components6/Data": comp_blocks,
            "Nets6/Data": net_blocks,
            "Rules6/Data": rule_blocks,
        },
    )


@pytest.fixture()
def sample_workspace(tmp_path: Path, sample_ole_schdoc: Path, sample_ole_pcbdoc: Path) -> Path:
    """Create a complete `.PrjPcb` workspace referencing the OLE2 schematic and PCB."""
    prj_path = tmp_path / "ESP32_Node.PrjPcb"
    proj = project_mod.create_project(
        name="ESP32_Node",
        documents=[sample_ole_schdoc.name, sample_ole_pcbdoc.name],
        parameters={"Revision": "1.0.0", "TargetFab": "JLCPCB"},
    )
    project_mod.save_project(proj, prj_path)
    return prj_path


# ── 1. OLE2 & Low-Level Stream Reader Tests (8 tests) ──────────────────


def test_ole_builder_produces_valid_olefile(sample_ole_schdoc: Path, sample_ole_pcbdoc: Path) -> None:
    assert olefile.isOleFile(str(sample_ole_schdoc))
    assert olefile.isOleFile(str(sample_ole_pcbdoc))
    assert ole_reader.is_ole_file(sample_ole_schdoc) is True


def test_list_ole_streams_nested_storages(sample_ole_pcbdoc: Path) -> None:
    streams = ole_reader.list_ole_streams(sample_ole_pcbdoc)
    assert "Board6/Data" in streams
    assert "Components6/Data" in streams
    assert "Nets6/Data" in streams
    assert "Rules6/Data" in streams


def test_parse_pipe_record_prefers_utf8_keys() -> None:
    rec = ole_reader.parse_pipe_record("|RECORD=41|NAME=Author|TEXT=Legacy|%UTF8%TEXT=Yusran μC|")
    assert rec["RECORD"] == "41"
    assert rec["NAME"] == "Author"
    assert rec["TEXT"] == "Yusran μC"


def test_extract_parameter_blocks_standard_and_u16() -> None:
    std = pack_altium_blocks(["|A=1|B=2|", "|C=3|"])
    parsed_std = ole_reader.extract_parameter_blocks(std)
    assert len(parsed_std) == 2
    assert parsed_std[0]["A"] == "1"

    u16 = pack_altium_blocks(["|RULEKIND=Clearance|GAP=8mil|"], u16_prefix=True)
    parsed_u16 = ole_reader.extract_parameter_blocks(u16, has_u16_prefix=True)
    assert len(parsed_u16) == 1
    assert parsed_u16[0]["GAP"] == "8mil"


def test_parse_coord_to_mm_units() -> None:
    assert ole_reader.parse_coord_to_mm("25.4mm") == pytest.approx(25.4)
    assert ole_reader.parse_coord_to_mm("100mil") == pytest.approx(2.54)
    assert ole_reader.parse_coord_to_mm("1in") == pytest.approx(25.4)
    # 1,000,000 internal PCB units = 100 mil = 2.54 mm
    assert ole_reader.parse_coord_to_mm(1_000_000) == pytest.approx(2.54)
    assert ole_reader.parse_coord_to_mm(None) == 0.0


def test_is_ole_file_missing_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        ole_reader.is_ole_file(tmp_path / "nope.SchDoc")


def test_inspect_container_ole2_and_ascii(tmp_path: Path, sample_ole_schdoc: Path) -> None:
    ole_meta = ole_reader.inspect_container(sample_ole_schdoc)
    assert ole_meta["container_format"] == "ole2"
    assert "FileHeader" in ole_meta["streams"]

    ascii_file = tmp_path / "Simple.SchDoc"
    ascii_file.write_text("|HEADER=Protel|\n|RECORD=1|LIBREFERENCE=R|\n", encoding="utf-8")
    ascii_meta = ole_reader.inspect_container(ascii_file)
    assert ascii_meta["container_format"] == "ascii"
    assert ascii_meta["streams"] == []


def test_fallback_regex_extraction_on_interleaved_binary() -> None:
    noisy = b"\x01\x02\xff\x00|NAME=VCC|RECORD=17|\x00\x99\x88|NAME=GND|RECORD=17|\x00"
    recs = ole_reader.extract_parameter_blocks(noisy)
    assert len(recs) == 2
    assert {r["NAME"] for r in recs} == {"VCC", "GND"}


# ── 2. Project & OutJob Parser/Editor Tests (7 tests) ─────────────────


def test_project_create_save_and_reload(tmp_path: Path) -> None:
    prj_file = tmp_path / "Board.PrjPcb"
    proj = project_mod.create_project(
        name="Board",
        output_dir="FabOut",
        documents=["Power.SchDoc", "Main.PcbDoc", "Release.OutJob"],
        parameters={"Author": "Yusran"},
    )
    saved = project_mod.save_project(proj, prj_file)
    assert saved["saved"] is True

    loaded = project_mod.load_project(prj_file)
    info = project_mod.project_info(loaded)
    assert info["total_documents"] == 3
    assert info["document_counts"] == {"schematic": 1, "pcb": 1, "outjob": 1}
    assert info["parameters"]["Author"] == "Yusran"
    assert info["output_path"] == "FabOut"


def test_project_add_and_remove_document() -> None:
    proj = project_mod.create_project(name="Test")
    added = project_mod.add_document(proj, "Sensors.SchDoc")
    assert added["kind"] == "schematic"
    assert len(project_mod.list_documents(proj)) == 1

    with pytest.raises(ValueError, match="already registered"):
        project_mod.add_document(proj, "Sensors.SchDoc")

    assert project_mod.remove_document(proj, "Sensors.SchDoc") is True
    assert len(project_mod.list_documents(proj)) == 0


def test_project_set_parameter_create_and_update() -> None:
    proj = project_mod.create_project(name="ParamBoard")
    res1 = project_mod.set_parameter(proj, "BoardRev", "A")
    assert res1["updated"] == "created"
    res2 = project_mod.set_parameter(proj, "BoardRev", "B")
    assert res2["updated"] == "existing"
    assert project_mod.get_parameters(proj)["BoardRev"] == "B"


def test_project_set_empty_parameter_raises() -> None:
    proj = project_mod.create_project()
    with pytest.raises(ValueError):
        project_mod.set_parameter(proj, "   ", "1")


def test_project_filter_documents_by_kind() -> None:
    proj = project_mod.create_project(documents=["A.SchDoc", "B.SchDoc", "Layout.PcbDoc"])
    only_sch = project_mod.list_documents(proj, kind="schematic")
    assert len(only_sch) == 2
    only_pcb = project_mod.list_documents(proj, kind="pcb")
    assert len(only_pcb) == 1


def test_parse_outjob_outputs(tmp_path: Path) -> None:
    outjob = tmp_path / "JLCPCB.OutJob"
    outjob.write_text(
        "[OutputGroup1]\n"
        "Name=Fabrication Outputs\n"
        "OutputType1=Gerber X2\n"
        "OutputName1=Gerber X2 Files\n"
        "OutputDocumentPath1=ESP32.PcbDoc\n"
        "OutputEnabled1=1\n"
        "OutputType2=NC Drill\n"
        "OutputName2=NC Drill Files\n"
        "OutputDocumentPath2=ESP32.PcbDoc\n"
        "OutputEnabled2=0\n",
        encoding="utf-8",
    )
    parsed = project_mod.parse_outjob(outjob)
    assert parsed["total_outputs"] == 2
    assert parsed["outputs"][0]["type"] == "Gerber X2"
    assert parsed["outputs"][0]["enabled"] is True
    assert parsed["outputs"][1]["enabled"] is False


def test_load_missing_project_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        project_mod.load_project(tmp_path / "Missing.PrjPcb")


# ── 3. Schematic & BOM Extraction Tests (6 tests) ─────────────────────


def test_inspect_ole2_schematic(sample_ole_schdoc: Path) -> None:
    summary = schematic_mod.inspect_schematic(sample_ole_schdoc)
    assert summary["container_format"] == "ole2"
    assert summary["component_count"] == 2
    assert summary["wire_count"] == 1
    assert summary["power_nets"] == ["+3V3", "GND"]
    assert summary["signal_nets"] == ["I2C_SCL", "I2C_SDA"]
    assert summary["sheet_parameters"]["Author"] == "Yusran"


def test_list_components_with_pins_and_lcsc(sample_ole_schdoc: Path) -> None:
    res = schematic_mod.list_components(sample_ole_schdoc, include_pins=True)
    assert res["component_count"] == 2
    by_des = {c["designator"]: c for c in res["components"]}
    assert by_des["U1"]["footprint"] == "MODULE_ESP32-S3-WROOM-1"
    assert by_des["U1"]["lcsc_part"] == "C2913202"
    assert len(by_des["U1"]["pins"]) == 2
    assert by_des["C1"]["value"] == "100nF"
    assert by_des["C1"]["footprint"] == "C_0603_1608Metric"


def test_parse_ascii_schematic_fallback(tmp_path: Path) -> None:
    ascii_sch = tmp_path / "Power.SchDoc"
    ascii_sch.write_text(
        "|HEADER=Protel for Windows - Schematic Capture Ascii File Version 5.0|\n"
        "|RECORD=1|LIBREFERENCE=AMS1117-3.3|CURRENTPARTID=1|\n"
        "|RECORD=34|OWNERINDEX=0|TEXT=U2|\n"
        "|RECORD=41|OWNERINDEX=0|NAME=Value|TEXT=AMS1117-3.3|\n"
        "|RECORD=41|OWNERINDEX=0|NAME=LCSC|TEXT=C6186|\n"
        "|RECORD=45|OWNERINDEX=0|MODELNAME=SOT-223|MODELTYPE=PCBLIB|ISCURRENT=T|\n"
        "|RECORD=17|TEXT=+5V|\n",
        encoding="utf-8",
    )
    info = schematic_mod.list_components(ascii_sch)
    assert info["component_count"] == 1
    assert info["components"][0]["designator"] == "U2"
    assert info["components"][0]["footprint"] == "SOT-223"


def test_extract_bom_consolidates_identical_parts(tmp_path: Path, sample_ole_schdoc: Path) -> None:
    sheet2 = tmp_path / "Sensors.SchDoc"
    sheet2.write_text(
        "|HEADER=Protel|\n"
        "|RECORD=1|LIBREFERENCE=Cap|\n"
        "|RECORD=34|OWNERINDEX=0|TEXT=C2|\n"
        "|RECORD=41|OWNERINDEX=0|NAME=Value|TEXT=100nF|\n"
        "|RECORD=41|OWNERINDEX=0|NAME=LCSC|TEXT=C14663|\n"
        "|RECORD=45|OWNERINDEX=0|MODELNAME=C_0603_1608Metric|MODELTYPE=PCBLIB|\n",
        encoding="utf-8",
    )
    bom = schematic_mod.extract_bom([sample_ole_schdoc, sheet2])
    assert bom["total_components"] == 3
    assert bom["unique_line_items"] == 2
    assert bom["warning_count"] == 0
    cap_line = next(item for item in bom["items"] if item["value"] == "100nF")
    assert cap_line["quantity"] == 2
    assert cap_line["designators"] == ["C1", "C2"]


def test_extract_bom_flags_unannotated_missing_footprint_and_lcsc(tmp_path: Path) -> None:
    bad_sch = tmp_path / "Draft.SchDoc"
    bad_sch.write_text(
        "|HEADER=Protel|\n"
        "|RECORD=1|LIBREFERENCE=Res|\n"
        "|RECORD=34|OWNERINDEX=0|TEXT=R?|\n"
        "|RECORD=41|OWNERINDEX=0|NAME=Value|TEXT=4.7k|\n",
        encoding="utf-8",
    )
    bom = schematic_mod.extract_bom([bad_sch])
    issues = {w["issue"] for w in bom["warnings"]}
    assert "unannotated_designator" in issues
    assert "missing_footprint" in issues
    assert "missing_sourcing_id" in issues


def test_extract_bom_empty_list_raises() -> None:
    with pytest.raises(ValueError):
        schematic_mod.extract_bom([])


# ── 4. PCB Layout & DFM Inspection Tests (5 tests) ────────────────────


def test_pcb_board_info_dimensions_and_envelope(sample_ole_pcbdoc: Path) -> None:
    info = pcb_mod.board_info(sample_ole_pcbdoc)
    assert info["container_format"] == "ole2"
    assert info["width_mm"] == pytest.approx(60.0)
    assert info["height_mm"] == pytest.approx(45.0)
    assert info["fits_100x100mm_envelope"] is True
    assert info["copper_layer_count"] == 2
    assert info["footprint_count"] == 3
    assert info["net_count"] == 4
    assert info["rule_count"] == 2


def test_pcb_large_board_exceeds_prototype_envelope(tmp_path: Path) -> None:
    large_pcb = tmp_path / "LargeBackplane.PcbDoc"
    large_pcb.write_text("|RECORD=Board|BOARDWIDTH=140mm|BOARDHEIGHT=95mm|COPPERLAYERS=4|\n", encoding="utf-8")
    info = pcb_mod.board_info(large_pcb)
    assert info["fits_100x100mm_envelope"] is False
    assert info["copper_layer_count"] == 4


def test_pcb_list_footprints_detects_tiny_0402_hand_solder_warning(sample_ole_pcbdoc: Path) -> None:
    fps = pcb_mod.list_footprints(sample_ole_pcbdoc)
    assert fps["footprint_count"] == 3
    assert fps["hand_solder_warning_count"] == 1
    assert fps["hand_solder_warnings"][0]["designator"] == "R9"
    by_des = {f["designator"]: f for f in fps["footprints"]}
    assert by_des["C1"]["hand_solderable"] is True
    assert by_des["R9"]["hand_solderable"] is False


def test_pcb_list_nets(sample_ole_pcbdoc: Path) -> None:
    res = pcb_mod.list_pcb_nets(sample_ole_pcbdoc)
    assert res["net_count"] == 4
    assert "I2C_SDA" in res["nets"]


def test_pcb_list_rules_converts_mil_and_mm(sample_ole_pcbdoc: Path) -> None:
    res = pcb_mod.list_rules(sample_ole_pcbdoc)
    assert res["rule_count"] == 2
    by_name = {r["name"]: r for r in res["rules"]}
    assert by_name["Clearance_Default"]["gap_mm"] == pytest.approx(0.1524)
    assert by_name["Width_Power"]["preferred_width_mm"] == pytest.approx(0.5)


# ── 5. Session, Export, DRC Parser & Backend Tests (6 tests) ──────────


def test_session_undo_redo_and_locked_save(tmp_path: Path, sample_workspace: Path) -> None:
    sess = Session("unit_test_sess")
    sess.open_project(str(sample_workspace))
    assert sess.is_open is True
    assert sess.is_modified is False

    sess.checkpoint()
    project_mod.set_parameter(sess.project, "Revision", "2.0.0")  # type: ignore[arg-type]
    assert sess.is_modified is True
    assert project_mod.get_parameters(sess.project)["Revision"] == "2.0.0"  # type: ignore[arg-type]

    assert sess.undo() is True
    assert project_mod.get_parameters(sess.project)["Revision"] == "1.0.0"  # type: ignore[arg-type]

    assert sess.redo() is True
    assert project_mod.get_parameters(sess.project)["Revision"] == "2.0.0"  # type: ignore[arg-type]

    saved_json = Path(sess.save_state(session_dir=tmp_path))
    assert saved_json.is_file()
    payload = json.loads(saved_json.read_text(encoding="utf-8"))
    assert payload["session_id"] == "unit_test_sess"


def test_export_jlcpcb_bom_csv(tmp_path: Path, sample_ole_schdoc: Path) -> None:
    bom = schematic_mod.extract_bom([sample_ole_schdoc])
    csv_path = tmp_path / "BOM_JLCPCB.csv"
    res = export_mod.export_jlcpcb_bom_csv(bom, csv_path)
    assert res["exported"] is True

    with csv_path.open("r", encoding="utf-8") as handle:
        rows = list(csv.reader(handle))
    assert rows[0] == ["Comment", "Designator", "Footprint", "LCSC Part #"]
    assert len(rows) == 3
    assert rows[1][3] == "C14663" or rows[2][3] == "C14663"


def test_parse_drc_report_zero_and_nonzero(tmp_path: Path) -> None:
    clean_rpt = tmp_path / "DRC_Clean.rpt"
    clean_rpt.write_text(
        "Design Rule Verification Report\n"
        "Warnings : 0\n"
        "Rule Violations : 0\n"
        "Violations Found : 0\n",
        encoding="utf-8",
    )
    res_clean = verify_mod.parse_drc_report(clean_rpt)
    assert res_clean["passed"] is True
    assert res_clean["total_violations"] == 0

    fail_rpt = tmp_path / "DRC_Fail.rpt"
    fail_rpt.write_text(
        "Design Rule Verification Report\n"
        "Clearance Constraint (Gap=0.152mm) (All),(All)    3\n"
        "Short-Circuit Constraint (Allowed=No) (All),(All)    1\n"
        "Violations Found : 4\n",
        encoding="utf-8",
    )
    res_fail = verify_mod.parse_drc_report(fail_rpt)
    assert res_fail["passed"] is False
    assert res_fail["total_violations"] == 4


def test_verify_preflight_passes_valid_workspace(sample_workspace: Path) -> None:
    proj = project_mod.load_project(sample_workspace)
    report = verify_mod.preflight_project(proj)
    assert report["passed"] is True
    assert all(c["status"] == "PASS" for c in report["checks"])


def test_verify_preflight_detects_missing_document(tmp_path: Path) -> None:
    prj = tmp_path / "Broken.PrjPcb"
    proj = project_mod.create_project(name="Broken", documents=["Ghost.SchDoc"])
    project_mod.save_project(proj, prj)
    loaded = project_mod.load_project(prj)
    report = verify_mod.preflight_project(loaded)
    assert report["passed"] is False


def test_altium_backend_run_script_builder(tmp_path: Path) -> None:
    fake_ad = tmp_path / "AD24"
    fake_ad.mkdir()
    fake_exe = fake_ad / "X2.EXE"
    fake_exe.write_bytes(b"MZ")

    status = altium_backend.backend_status(str(fake_exe))
    assert status["available"] is True
    assert status["version_tag"] == "AD24"

    argv = altium_backend.build_run_script_args(
        str(tmp_path / "Board.PrjPcb"),
        "RunBatchDRC",
        explicit_exe=str(fake_exe),
    )
    assert argv[0] == str(fake_exe.resolve())
    assert "-RScriptingSystem:RunScript(" in argv[1]
    assert 'ProcName="RunBatchDRC"' in argv[1]


# ── 6. Click CLI `--json` End-to-End Subcommand Tests (4 tests) ───────


def test_cli_project_info_and_preflight_json(sample_workspace: Path) -> None:
    runner = CliRunner()
    res_info = runner.invoke(cli, ["--json", "--project", str(sample_workspace), "project", "info"])
    assert res_info.exit_code == 0, res_info.output
    data = json.loads(res_info.output)
    assert data["project_name"] == "ESP32_Node"
    assert data["total_documents"] == 2

    res_pre = runner.invoke(cli, ["--json", "--project", str(sample_workspace), "verify", "preflight"])
    assert res_pre.exit_code == 0, res_pre.output
    assert json.loads(res_pre.output)["passed"] is True


def test_cli_schematic_and_pcb_json(sample_ole_schdoc: Path, sample_ole_pcbdoc: Path) -> None:
    runner = CliRunner()
    res_sch = runner.invoke(cli, ["--json", "schematic", "list-components", str(sample_ole_schdoc)])
    assert res_sch.exit_code == 0
    assert json.loads(res_sch.output)["component_count"] == 2

    res_pcb = runner.invoke(cli, ["--json", "pcb", "board-info", str(sample_ole_pcbdoc)])
    assert res_pcb.exit_code == 0
    pcb_data = json.loads(res_pcb.output)
    assert pcb_data["width_mm"] == pytest.approx(60.0)
    assert pcb_data["fits_100x100mm_envelope"] is True


def test_cli_bom_export_jlcpcb_json(tmp_path: Path, sample_workspace: Path) -> None:
    runner = CliRunner()
    out_csv = tmp_path / "JLCPCB_Out.csv"
    res = runner.invoke(
        cli,
        ["--json", "--project", str(sample_workspace), "bom", "export-jlcpcb", "-o", str(out_csv)],
    )
    assert res.exit_code == 0, res.output
    payload = json.loads(res.output)
    assert payload["exported"] is True
    assert payload["line_items"] == 2
    assert out_csv.is_file()


def test_cli_backend_status_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["--json", "backend", "status"])
    assert res.exit_code == 0
    payload = json.loads(res.output)
    assert payload["fast_read_ole2_ready"] is True


# ── 7. Phase 2: DelphiScript & OutJob Codegen Tests (7 tests) ─────────


def test_escape_pascal_string_quotes_and_long_chunking() -> None:
    assert delphiscript_gen.escape_pascal_string("") == "''"
    assert delphiscript_gen.escape_pascal_string("Andi's Board") == "'Andi''s Board'"

    long_path = "C:\\" + ("VeryLongFolderName\\" * 12) + "Board.PrjPcb"
    expr = delphiscript_gen.escape_pascal_string(long_path)
    assert " + " in expr
    # Reconstruct string by evaluating the literal segments
    segments = [seg.strip()[1:-1].replace("''", "'") for seg in expr.split(" + ")]
    assert "".join(segments) == long_path


def test_generate_prjscr_content() -> None:
    prjscr_text = delphiscript_gen.generate_prjscr_content("AltiumDrcBatch.pas")
    sections = dict(project_mod.parse_ini_sections(prjscr_text))
    assert dict(sections["Design"])["Version"] == "1.0"
    assert dict(sections["Document1"])["DocumentPath"] == "AltiumDrcBatch.pas"


def test_render_erc_compile_pas_auto_close_vs_keep_open(tmp_path: Path) -> None:
    prj = tmp_path / "Node.PrjPcb"
    out = tmp_path / "erc.json"
    pas_keep = delphiscript_gen.render_erc_compile_pas(str(prj), str(out), auto_close=False)
    assert "Procedure RunBatchERC;" in pas_keep
    assert "Project.DM_Compile" in pas_keep
    assert "TerminateWithExitCode(0);" not in pas_keep

    pas_close = delphiscript_gen.render_erc_compile_pas(str(prj), str(out), auto_close=True)
    assert "TerminateWithExitCode(0);" in pas_close


def test_render_drc_batch_pas_contains_violation_iterator(tmp_path: Path) -> None:
    pas = delphiscript_gen.render_drc_batch_pas(
        str(tmp_path / "drc.json"),
        project_path=str(tmp_path / "Node.PrjPcb"),
        pcb_path=str(tmp_path / "Node.PcbDoc"),
        auto_close=False,
    )
    assert "Procedure RunBatchDRC;" in pas
    assert "RunProcess('PCB:RunDesignRuleCheck');" in pas
    assert "eViolationObject" in pas


def test_render_outjob_batch_pas_generate_and_publish_pdf(tmp_path: Path) -> None:
    pas_gen = delphiscript_gen.render_outjob_batch_pas(
        str(tmp_path / "Node.PrjPcb"),
        str(tmp_path / "Fab.OutJob"),
        str(tmp_path / "out.json"),
        run_generate_files=True,
        run_publish_pdf=False,
    )
    assert "WorkspaceManager:GenerateReport" in pas_gen
    assert "PublishToPDF" not in pas_gen

    pas_pdf = delphiscript_gen.render_outjob_batch_pas(
        str(tmp_path / "Node.PrjPcb"),
        str(tmp_path / "Pdf.OutJob"),
        str(tmp_path / "pdf.json"),
        run_generate_files=False,
        run_publish_pdf=True,
    )
    assert "PublishToPDF" in pas_pdf
    assert "WorkspaceManager:Print" in pas_pdf


def test_generate_standard_outjob_gerber_drill_and_pdf(tmp_path: Path) -> None:
    oj_text = delphiscript_gen.generate_standard_outjob(
        pcb_doc_name="ESP32.PcbDoc",
        project_doc_name="ESP32.PrjPcb",
        enable_gerber=True,
        enable_drill=True,
        enable_pickplace=True,
        enable_bom=True,
        enable_pdf_schematic=True,
    )
    oj_file = tmp_path / "Generated.OutJob"
    oj_file.write_text(oj_text, encoding="utf-8")
    parsed = project_mod.parse_outjob(oj_file)
    assert parsed["total_outputs"] == 5
    types = {o["type"] for o in parsed["outputs"]}
    assert "Gerber X2" in types
    assert "NC Drill" in types
    assert "Schematic Print" in types


def test_write_script_bundle_creates_prjscr_pas_and_extras(tmp_path: Path) -> None:
    bundle = delphiscript_gen.write_script_bundle(
        tmp_path / "bundle",
        unit_name="BatchUnit",
        proc_name="RunJob",
        pas_source="Procedure RunJob;\nBegin\nEnd;\n",
        extra_files={"Auto.OutJob": "[OutputJobFile]\nVersion=1.0\n"},
    )
    assert Path(bundle["prjscr_path"]).is_file()
    assert Path(bundle["pas_path"]).is_file()
    assert Path(bundle["extra_files"]["Auto.OutJob"]).is_file()


# ── 8. Phase 2: CPL Export, Gerber ZIP, ERC/DRC & Simulated X2 (11 tests)


def test_export_jlcpcb_cpl_csv_top_bottom_and_rotation_offsets(
    tmp_path: Path, sample_ole_pcbdoc: Path
) -> None:
    cpl_csv = tmp_path / "CPL_JLCPCB.csv"
    res = export_mod.export_jlcpcb_cpl_csv(
        sample_ole_pcbdoc,
        cpl_csv,
        rotation_offsets={"R_0402": 270.0},
        exclude_designators={"C1"},
    )
    assert res["exported"] is True
    assert res["component_count"] == 2
    assert res["rotation_corrected_count"] == 1

    with cpl_csv.open("r", encoding="utf-8") as handle:
        rows = list(csv.reader(handle))
    assert rows[0] == ["Designator", "Mid X", "Mid Y", "Layer", "Rotation"]
    by_des = {r[0]: r for r in rows[1:]}
    assert "C1" not in by_des
    assert by_des["U1"] == ["U1", "25.000mm", "22.500mm", "Top", "90"]
    # R9 base rotation 180 + 270 offset = 450 % 360 = 90 on Bottom layer
    assert by_des["R9"] == ["R9", "15.000mm", "10.000mm", "Bottom", "90"]


def test_package_fabrication_zip_collects_gerbers_and_drills(tmp_path: Path) -> None:
    fab = tmp_path / "Fabrication Outputs"
    fab.mkdir()
    (fab / "Node.GTL").write_text("G04*%\n", encoding="utf-8")
    (fab / "Node.GBL").write_text("G04*%\n", encoding="utf-8")
    (fab / "Node.GKO").write_text("G04*%\n", encoding="utf-8")
    (fab / "Node.DRL").write_text("M48\n", encoding="utf-8")
    (fab / "ignore_notes.md").write_text("# Not a gerber", encoding="utf-8")

    out_zip = tmp_path / "Release.zip"
    res = export_mod.package_fabrication_zip(fab, out_zip)
    assert res["packaged"] is True
    assert res["file_count"] == 4
    assert "ignore_notes.md" not in res["files"]
    assert out_zip.is_file()


def test_package_fabrication_zip_empty_dir_raises(tmp_path: Path) -> None:
    empty_dir = tmp_path / "EmptyOut"
    empty_dir.mkdir()
    with pytest.raises(ValueError, match="No Gerber or NC Drill"):
        export_mod.package_fabrication_zip(empty_dir, tmp_path / "Out.zip")


def test_classify_erc_messages_errors_warnings_infos() -> None:
    msgs = [
        {"index": 0, "class": "Error", "text": "Duplicate Component Designator U1"},
        {"index": 1, "class": "Warning", "text": "Net I2C_SDA has no driving source"},
        {"index": 2, "class": "Info", "text": "Compile successful"},
    ]
    summary = verify_mod.classify_erc_messages(msgs)
    assert summary["error_count"] == 1
    assert summary["warning_count"] == 1
    assert summary["info_count"] == 1


def test_run_erc_emit_script_only_bundle(tmp_path: Path, sample_workspace: Path) -> None:
    bundle_dir = tmp_path / "erc_scripts"
    res = verify_mod.run_erc(
        sample_workspace,
        emit_script_dir=bundle_dir,
        emit_script_only=True,
        auto_close=True,
    )
    assert res["mode"] == "script-bundle-only"
    assert res["job"] == "erc"
    assert Path(res["bundle"]["prjscr_path"]).is_file()
    assert Path(res["bundle"]["pas_path"]).is_file()


def test_run_drc_emit_script_only_resolves_pcb_from_project(
    tmp_path: Path, sample_workspace: Path
) -> None:
    bundle_dir = tmp_path / "drc_scripts"
    res = verify_mod.run_drc(
        sample_workspace,
        emit_script_dir=bundle_dir,
        emit_script_only=True,
        auto_close=False,
    )
    assert res["mode"] == "script-bundle-only"
    assert res["pcb_path"].endswith("ESP32_Sensor.PcbDoc")
    assert Path(res["bundle"]["pas_path"]).is_file()


def test_run_outjob_export_gerber_and_pdf_emit_script_only(
    tmp_path: Path, sample_workspace: Path
) -> None:
    gerber_res = export_mod.run_outjob_export(
        sample_workspace,
        preset="gerber",
        emit_script_dir=tmp_path / "gerber_scripts",
        emit_script_only=True,
    )
    assert gerber_res["preset"] == "gerber"
    assert gerber_res["run_generate_files"] is True
    assert gerber_res["run_publish_pdf"] is False
    assert Path(gerber_res["outjob_path"]).is_file()

    pdf_res = export_mod.run_outjob_export(
        sample_workspace,
        preset="pdf-schematic",
        emit_script_dir=tmp_path / "pdf_scripts",
        emit_script_only=True,
    )
    assert pdf_res["preset"] == "pdf-schematic"
    assert pdf_res["run_generate_files"] is False
    assert pdf_res["run_publish_pdf"] is True


class _DummyCompletedPopen:
    def __init__(self) -> None:
        self.returncode = 0

    def poll(self) -> int:
        return 0

    def communicate(self) -> tuple[str, str]:
        return ("", "")

    def terminate(self) -> None:
        pass


def test_run_erc_with_simulated_x2_runner(
    tmp_path: Path, sample_workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_exe = tmp_path / "AD24" / "X2.EXE"
    fake_exe.parent.mkdir()
    fake_exe.write_bytes(b"MZ")

    bundle_dir = tmp_path / "erc_live"

    def _fake_popen(argv, **kwargs):
        result_file = bundle_dir / "erc_result.json"
        result_file.write_text(
            json.dumps(
                {
                    "completed": True,
                    "job": "erc",
                    "compiled": True,
                    "message_count": 1,
                    "messages": [
                        {"index": 0, "class": "Warning", "text": "Unconnected pin U1-3"}
                    ],
                }
            ),
            encoding="utf-8",
        )
        return _DummyCompletedPopen()

    monkeypatch.setattr(altium_backend, "is_altium_process_running", lambda: True)
    monkeypatch.setattr(altium_backend.subprocess, "Popen", _fake_popen)

    res = verify_mod.run_erc(
        sample_workspace,
        emit_script_dir=bundle_dir,
        explicit_exe=str(fake_exe),
        timeout_sec=5.0,
    )
    assert res["passed"] is True
    assert res["error_count"] == 0
    assert res["warning_count"] == 1
    assert res["execution_mode"] == "attached-instance"


def test_run_drc_with_simulated_x2_runner_merges_rpt_report(
    tmp_path: Path, sample_workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_exe = tmp_path / "AD24" / "X2.EXE"
    fake_exe.parent.mkdir(exist_ok=True)
    fake_exe.write_bytes(b"MZ")

    bundle_dir = tmp_path / "drc_live"

    def _fake_popen(argv, **kwargs):
        rpt = sample_workspace.parent / "Design Rule Check - ESP32_Sensor.rpt"
        rpt.write_text(
            "Design Rule Verification Report\n"
            "Clearance Constraint Rule (Gap=0.152mm)    2\n"
            "Violations Found : 2\n",
            encoding="utf-8",
        )
        (bundle_dir / "drc_result.json").write_text(
            json.dumps(
                {
                    "completed": True,
                    "job": "drc",
                    "total_violations": 2,
                    "passed": False,
                }
            ),
            encoding="utf-8",
        )
        return _DummyCompletedPopen()

    monkeypatch.setattr(altium_backend, "is_altium_process_running", lambda: False)
    monkeypatch.setattr(altium_backend.subprocess, "Popen", _fake_popen)

    res = verify_mod.run_drc(
        sample_workspace,
        emit_script_dir=bundle_dir,
        explicit_exe=str(fake_exe),
        timeout_sec=5.0,
    )
    assert res["passed"] is False
    assert res["total_violations"] == 2
    assert res["execution_mode"] == "cold-start"
    assert len(res["rule_summaries"]) == 1


def test_run_outjob_gerber_with_simulated_x2_and_zip_packaging(
    tmp_path: Path, sample_workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_exe = tmp_path / "AD24" / "X2.EXE"
    fake_exe.parent.mkdir(exist_ok=True)
    fake_exe.write_bytes(b"MZ")

    bundle_dir = tmp_path / "gerber_live"
    zip_out = tmp_path / "JLCPCB_Gerbers.zip"

    def _fake_popen(argv, **kwargs):
        fab_dir = sample_workspace.parent / "Fabrication Outputs"
        fab_dir.mkdir(exist_ok=True)
        (fab_dir / "ESP32_Sensor.GTL").write_text("G04*%\n", encoding="utf-8")
        (fab_dir / "ESP32_Sensor.DRL").write_text("M48\n", encoding="utf-8")
        (bundle_dir / "export_gerber_result.json").write_text(
            json.dumps({"completed": True, "job": "outjob", "executed": True}),
            encoding="utf-8",
        )
        return _DummyCompletedPopen()

    monkeypatch.setattr(altium_backend, "is_altium_process_running", lambda: True)
    monkeypatch.setattr(altium_backend.subprocess, "Popen", _fake_popen)

    res = export_mod.run_outjob_export(
        sample_workspace,
        preset="gerber",
        zip_output_path=zip_out,
        emit_script_dir=bundle_dir,
        explicit_exe=str(fake_exe),
        timeout_sec=5.0,
    )
    assert res["executed"] is True
    assert res["zip_package"]["packaged"] is True
    assert res["zip_package"]["file_count"] == 2
    assert zip_out.is_file()


def test_execute_batch_job_timeout_raises_clean_runtime_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_exe = tmp_path / "AD24" / "X2.EXE"
    fake_exe.parent.mkdir(exist_ok=True)
    fake_exe.write_bytes(b"MZ")
    prjscr = tmp_path / "NoOutput.PrjScr"
    prjscr.write_text("[Design]\nVersion=1.0\n", encoding="utf-8")

    monkeypatch.setattr(altium_backend, "is_altium_process_running", lambda: False)
    monkeypatch.setattr(altium_backend.subprocess, "Popen", lambda *a, **kw: _DummyCompletedPopen())

    with pytest.raises(RuntimeError, match="did not produce"):
        altium_backend.execute_batch_job(
            prjscr,
            proc_name="RunMissing",
            result_json_path=tmp_path / "never_written.json",
            timeout_sec=1.0,
            poll_interval_sec=0.05,
            explicit_exe=str(fake_exe),
        )


# ── 9. Phase 2: Click CLI `--json` Subcommand Tests (4 tests) ─────────


def test_cli_export_cpl_jlcpcb_with_offset_json(
    tmp_path: Path, sample_workspace: Path
) -> None:
    runner = CliRunner()
    out_cpl = tmp_path / "CPL_Out.csv"
    res = runner.invoke(
        cli,
        [
            "--json",
            "--project",
            str(sample_workspace),
            "export",
            "cpl-jlcpcb",
            "-o",
            str(out_cpl),
            "--offset",
            "R_0402=180",
        ],
    )
    assert res.exit_code == 0, res.output
    payload = json.loads(res.output)
    assert payload["exported"] is True
    assert payload["component_count"] == 3
    assert payload["rotation_corrected_count"] == 1


def test_cli_verify_erc_and_drc_emit_script_only_json(
    tmp_path: Path, sample_workspace: Path
) -> None:
    runner = CliRunner()
    res_erc = runner.invoke(
        cli,
        [
            "--json",
            "--project",
            str(sample_workspace),
            "verify",
            "erc",
            "--script-dir",
            str(tmp_path / "erc_cli"),
            "--emit-script-only",
        ],
    )
    assert res_erc.exit_code == 0, res_erc.output
    assert json.loads(res_erc.output)["mode"] == "script-bundle-only"

    res_drc = runner.invoke(
        cli,
        [
            "--json",
            "--project",
            str(sample_workspace),
            "verify",
            "drc",
            "--script-dir",
            str(tmp_path / "drc_cli"),
            "--emit-script-only",
        ],
    )
    assert res_drc.exit_code == 0, res_drc.output
    assert json.loads(res_drc.output)["job"] == "drc"


def test_cli_export_gerber_and_pdf_emit_script_only_json(
    tmp_path: Path, sample_workspace: Path
) -> None:
    runner = CliRunner()
    res_gerber = runner.invoke(
        cli,
        [
            "--json",
            "--project",
            str(sample_workspace),
            "export",
            "gerber",
            "--script-dir",
            str(tmp_path / "gerber_cli"),
            "--emit-script-only",
        ],
    )
    assert res_gerber.exit_code == 0, res_gerber.output
    assert json.loads(res_gerber.output)["preset"] == "gerber"

    res_pdf = runner.invoke(
        cli,
        [
            "--json",
            "--project",
            str(sample_workspace),
            "export",
            "pdf-schematic",
            "--script-dir",
            str(tmp_path / "pdf_cli"),
            "--emit-script-only",
        ],
    )
    assert res_pdf.exit_code == 0, res_pdf.output
    assert json.loads(res_pdf.output)["run_publish_pdf"] is True


def test_cli_export_zip_gerbers_json(tmp_path: Path) -> None:
    runner = CliRunner()
    src = tmp_path / "raw_gerbers"
    src.mkdir()
    (src / "Top.GTL").write_text("G04*%\n", encoding="utf-8")
    out_zip = tmp_path / "Out.zip"

    res = runner.invoke(cli, ["--json", "export", "zip-gerbers", str(src), "-o", str(out_zip)])
    assert res.exit_code == 0, res.output
    assert json.loads(res.output)["file_count"] == 1
