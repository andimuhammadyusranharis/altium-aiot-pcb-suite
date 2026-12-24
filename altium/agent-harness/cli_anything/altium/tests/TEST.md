# TEST.md — Test Plan for `cli-anything-altium`

## 1. Test Inventory Plan

- `test_core.py`: **36 unit & CLI integration tests** (100% self-contained, zero dependency on an installed Altium license; runs on Linux/macOS/Windows CI using authentic MS-CFB v3 OLE2 binary fixtures and ASCII fixtures).
- `test_full_e2e.py`: **4 E2E environment & workflow tests** verifying `X2.EXE` AD24 backend resolution and end-to-end project/schematic/PCB/BOM/JLCPCB CSV audit workflows.

## 2. Unit Test Plan (`test_core.py`)

| Module | Coverage Focus | Planned Tests |
| :--- | :--- | :---: |
| `utils/ole_reader.py` | Pipe record parsing, `%UTF8%` override, 4-byte & `u16+u32` parameter blocks, coordinate unit conversions (`mm`, `mil`, `in`, internal `1e4` units), OLE2 container stream discovery | 8 |
| `core/project.py` | `.PrjPcb` create/save/load, document classification, add/remove document, duplicate guard, parameter create/update, `.OutJob` output group inspection | 7 |
| `core/schematic.py` | Authentic OLE2 `.SchDoc` & ASCII `.SchDoc` component/pin/power-port/net-label/footprint/LCSC extraction, multi-sheet BOM consolidation, `?` designator & missing footprint/LCSC warnings | 6 |
| `core/pcb.py` | Authentic OLE2 `.PcbDoc` (`Board6`, `Components6`, `Nets6`, `Rules6`) & ASCII `.PcbDoc` dimensions (mm), `<=100x100mm` envelope check, copper layers, `<0603` hand-solder warnings, rules | 5 |
| `core/session.py`, `export.py`, `verify.py`, `altium_backend.py` | Undo/redo checkpoints, `_locked_save_json`, JLCPCB 4-column BOM CSV, `.rpt` DRC parser, preflight DFM check, `X2.EXE` RunScript argv builder | 6 |
| `altium_cli.py` | Click `CliRunner` `--json` end-to-end CLI subcommands (`project`, `schematic`, `pcb`, `bom`, `verify`, `session`, `backend`) | 4 |

## 3. Realistic Workflow Scenarios

1. **ESP32-S3 Sensor Node Pre-Fabrication Audit:**
   - Open `.PrjPcb` -> inspect OLE2 `.SchDoc` & `.PcbDoc` -> run `verify preflight` -> extract consolidated BOM -> export `BOM_JLCPCB.csv` -> parse Altium `.rpt` DRC report.
