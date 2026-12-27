# ALTIUM.md — Agent Harness Architecture for Altium Designer (v0.2.0)

## Backend Analysis

Altium Designer (`X2.EXE`, AD18–AD24+) uses a hybrid project file model:
- **`.PrjPcb`, `.PrjScr`, & `.OutJob`**: Plain-text INI sections (`[Design]`, `[Document1]`, `[Parameter1]`, `[OutputGroup1]`). Safe for deterministic Python read/write with undo/redo checkpoints.
- **`.SchDoc`**: OLE2 Compound File (`FileHeader`, `Additional`, `Storage` streams) containing 4-byte length-prefixed pipe-delimited records (`|RECORD=1|LIBREFERENCE=...|`), or line-delimited ASCII Schematic Capture v5.0 records.
- **`.PcbDoc`**: OLE2 Compound File (`Board6/Data`, `Components6/Data`, `Nets6/Data`, `Rules6/Data`, `Classes6/Data`) containing length-prefixed pipe-delimited parameter blocks, or ASCII PCB records.

## Dual-Layer Execution Strategy

1. **Fast-Read Layer (`<50 ms`, Phase 1 + Direct CPL):**
   - Read-only extraction of project hierarchy, components, pins, power ports, net labels, footprints, board dimensions, design rules, consolidated 4-column JLCPCB BOM CSVs, and 5-column JLCPCB Pick-and-Place CPL CSVs using `olefile` + INI parsing.
   - Never mutates binary `.SchDoc`/`.PcbDoc` bytes directly.
2. **Native Engine Layer (`X2.EXE` Batch DelphiScript, Phase 2):**
   - Generates self-contained `.PrjScr` + `.pas` (+ auto-configured `.OutJob`) bundles and invokes `-RScriptingSystem:RunScript(ProjectName="...|ProcName="Unit.pas>Proc")`.
   - **Live Attached Mode:** Detects if `X2.EXE` is already open (`tasklist`), dispatches IPC script execution (~1–2s), omits `TerminateWithExitCode(0)` so the user's open Altium session stays alive, and polls for atomic `result.json`.
   - **Cold-Start Batch Mode:** Launches `X2.EXE`, runs compilation (`DM_Compile`), DRC (`PCB:RunDesignRuleCheck`), or OutJob reports (`WorkspaceManager:GenerateReport` / `WorkspaceManager:Print` `PublishToPDF`), writes `result.json`, and terminates cleanly.
