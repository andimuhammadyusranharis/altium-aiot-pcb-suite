# TEST.md — Test Plan for `cli-anything-altium` (v0.2.0)

## 1. Test Inventory Plan

- `test_core.py`: **58 unit & CLI integration tests** (100% self-contained, runs on Linux/macOS/Windows CI without an Altium license using authentic MS-CFB v3 OLE2 binary fixtures, ASCII fixtures, and simulated `X2.EXE` batch runners).
- `test_full_e2e.py`: **5 E2E environment & workflow tests** verifying `X2.EXE` AD24 backend resolution, direct BOM + CPL JLCPCB generation, and DelphiScript/OutJob bundle emission on Windows.

## 2. Unit Test Plan (`test_core.py`)

| Module | Coverage Focus | Tests |
| :--- | :--- | :---: |
| `utils/ole_reader.py` | Pipe record parsing, `%UTF8%` override, 4-byte & `u16+u32` blocks, coordinate conversions, OLE2 container streams | 8 |
| `core/project.py` | `.PrjPcb` create/save/load, document classification, add/remove document, parameter create/update, `.OutJob` inspection | 7 |
| `core/schematic.py` | Authentic OLE2 `.SchDoc` & ASCII `.SchDoc` components/pins/nets/footprints/LCSC, multi-sheet BOM consolidation & warnings | 6 |
| `core/pcb.py` | Authentic OLE2 `.PcbDoc` (`Board6`, `Components6`, `Nets6`, `Rules6`) & ASCII `.PcbDoc` dimensions, `<=100x100mm` envelope, `<0603` warnings, rules | 5 |
| `core/session.py` & Phase 1 `verify`/`export` | Undo/redo checkpoints, `_locked_save_json`, JLCPCB BOM CSV, `.rpt` DRC parser, preflight check, `X2.EXE` argv builder | 6 |
| **Phase 2:** `utils/delphiscript_gen.py` | Pascal string escaping & >100-char literal chunking, `.PrjScr` INI, `RunBatchERC`, `RunBatchDRC`, `RunBatchOutJob`, auto-`.OutJob` generator, bundle writer | 7 |
| **Phase 2:** `core/export.py` & `verify.py` & `altium_backend.py` | Direct JLCPCB 5-column CPL CSV + rotation offsets + exclusions, Gerber/Drill `.zip` packager, ERC message classifier, `--emit-script-only` bundles, simulated `X2.EXE` ERC/DRC/Gerber execution & timeout guard | 11 |
| `altium_cli.py` (Phase 1 + Phase 2) | Click `CliRunner` `--json` subcommands across `project`, `schematic`, `pcb`, `bom`, `verify` (`preflight`, `erc`, `drc`), `export` (`cpl-jlcpcb`, `gerber`, `pdf-schematic`, `zip-gerbers`), `backend` | 8 |
