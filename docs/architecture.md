# Dual-Layer Architecture (`cli-anything-altium`)

## Why Dual-Layer?

Altium Designer stores schematic (`.SchDoc`) and PCB layout (`.PcbDoc`) documents inside
**Microsoft Compound File Binary (OLE2 / MS-CFB)** containers, while project (`.PrjPcb`)
and output job (`.OutJob`) files use INI-style UTF-8/ANSI sections.

1. **Fast-Read Layer (`utils/ole_reader.py` + `core/`):**
   - Reads `.PrjPcb` and `.OutJob` via deterministic section parsers.
   - Reads `.SchDoc` (`FileHeader`, `Additional`) and `.PcbDoc` (`Board6/Data`,
     `Components6/Data`, `Nets6/Data`, `Rules6/Data`, `Classes6/Data`) streams in `<50 ms`
     using `olefile`, with full fallback support for Altium ASCII `.SchDoc`/`.PcbDoc` files.
   - Strict **read-only** binary access guarantees zero risk of `.PcbDoc` corruption and
     allows unit tests (`test_core.py`) to run on Linux/macOS/Windows CI runners without
     an Altium Designer license.

2. **Native Engine Layer (`utils/altium_backend.py` — Phase 2):**
   - Locates `X2.EXE` (e.g., `C:\Program Files\Altium\AD24\X2.EXE`).
   - Executes generated DelphiScript routines via `-RScriptingSystem:RunScript(...)`
     for official ERC/DRC compilation, rule updates, and fabrication exports.
