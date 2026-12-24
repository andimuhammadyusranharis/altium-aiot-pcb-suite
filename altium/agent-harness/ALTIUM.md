# ALTIUM.md — Agent Harness Architecture for Altium Designer

## Backend Analysis

Altium Designer (`X2.EXE`, AD18–AD24+) uses a hybrid project file model:
- **`.PrjPcb` & `.OutJob`**: Plain-text INI sections (`[Design]`, `[Document1]`, `[Parameter1]`, `[OutputGroup1]`). Safe for deterministic Python read/write with undo/redo checkpoints.
- **`.SchDoc`**: OLE2 Compound File (`FileHeader`, `Additional`, `Storage` streams) containing 4-byte length-prefixed pipe-delimited records (`|RECORD=1|LIBREFERENCE=...|`), or line-delimited ASCII Schematic Capture v5.0 records.
- **`.PcbDoc`**: OLE2 Compound File (`Board6/Data`, `Components6/Data`, `Nets6/Data`, `Rules6/Data`, `Classes6/Data`) containing length-prefixed pipe-delimited parameter blocks, or ASCII PCB records.

## Dual-Layer Execution Strategy

1. **Fast-Read Layer (`<50 ms`, Phase 1):** Read-only extraction of project hierarchy, components, pins, power ports, net labels, footprints, board dimensions, design rules, and aggregated BOMs using `olefile` + INI parsing. Never mutates binary `.SchDoc`/`.PcbDoc` bytes directly.
2. **Native Engine Layer (`X2.EXE`, Phase 2):** Executes generated DelphiScript routines (`-RScriptingSystem:RunScript(...)`) against a live or headless Altium Designer 24 instance for ERC/DRC compilation and Gerber/NC Drill/BOM/CPL exports.
