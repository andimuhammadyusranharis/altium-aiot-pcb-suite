# ⚡ Altium AIoT PCB Suite (`cli-anything-altium` + Phase-Gated PCB Skills)

<p align="center">
  <img src="https://img.shields.io/badge/python-%E2%89%A53.10-blue?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Altium_Designer-AD18--AD24+-A5915F?logo=altiumdesigner&logoColor=white" alt="Altium Designer">
  <img src="https://img.shields.io/badge/CLI--Anything-Agent--Native-00CED1" alt="CLI-Anything">
  <img src="https://img.shields.io/badge/output-JSON_%2B_Stateful_REPL-blueviolet" alt="JSON + REPL">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="MIT License">
</p>

> **Bridging AI Coding Agents and Industrial Electronic Design Automation (Altium Designer)**  
> Combines a deterministic, agent-native **`cli-anything-altium`** harness with **4-Phase Evidence-Gated Embedded/AIoT PCB Design Skills** (ESP32 / STM32 / Sensor Nodes).

---

## 🎯 Overview

Most open-source AI PCB design tools target text-based formats only, leaving **Altium Designer**—the industry standard in professional Embedded Systems—without a structured, deterministic CLI harness in the [`HKUDS/CLI-Anything`](https://github.com/HKUDS/CLI-Anything) ecosystem.

**Altium AIoT PCB Suite** solves this with a **Dual-Layer Architecture**:
1. **⚡ Fast-Read Binary/INI Backend (`<50 ms`, No GUI Required):** Parses `.PrjPcb`, `.OutJob`, and OLE2 Compound Binary streams inside `.SchDoc` and `.PcbDoc` read-only via Python (`olefile`)—zero risk of binary corruption and 100% testable in CI without an Altium license.
2. **🔧 Native `X2.EXE` Headless/Batch Engine (Phase 2):** Drives Altium Designer (`AD24`+) via generated DelphiScript (`.pas` / `.PrjScr`) for ERC/DRC compilation and manufacturing exports (Gerber X2, NC Drill, JLCPCB BOM & Pick-and-Place CPL, 3D STEP, Schematic PDF).
3. **🛡️ 4-Phase Deterministic Gate Engine (`gates/`):** Separates LLM reasoning (`.agents/skills/`) from deterministic engineering verification (`exit_code == 0` + `gate_report.json`).

---

## 🏗️ System Architecture

```mermaid
flowchart TD
    Agent["AI Coding Agent (Antigravity / Claude Code / Codex / Cursor)"] --> Skills["Modular PCB-Skills (.agents/skills/)"]
    Skills --> Gates["Deterministic Gate Engine (gates/gate_runner.py)"]
    Gates -->|"Invoke --json"| CLI["cli-anything-altium (Click + ReplSkin)"]
    CLI -->|"Fast Read (<50ms, olefile + INI)"| Files[".PrjPcb / .SchDoc / .PcbDoc / .OutJob"]
    CLI -->|"Batch DelphiScript (.pas)"| AD24["Altium Designer 24 (X2.EXE)"]
    AD24 --> Fab["Gerber X2, NC Drill, BOM.csv, CPL.csv, DRC.json"]
    Gates -->|"gate_report.json"| Dash["Web DFM & BOM Audit Dashboard (HTML/JS)"]
```

---

## 🚀 Quick Start (Phase 1 MVP)

### 1. Install `cli-anything-altium` (Editable Mode)

```powershell
cd altium/agent-harness
python -m pip install -e ".[dev]"
```

### 2. Inspect Altium Projects, Schematics, PCBs & Extract BOM

```powershell
# Interactive Stateful REPL (with undo/redo & command history)
cli-anything-altium

# Machine-readable JSON output for AI Agents
cli-anything-altium --json --project path/to/Board.PrjPcb project info
cli-anything-altium --json schematic list-components path/to/MCU.SchDoc
cli-anything-altium --json schematic list-nets path/to/MCU.SchDoc
cli-anything-altium --json pcb board-info path/to/Layout.PcbDoc
cli-anything-altium --json pcb list-footprints path/to/Layout.PcbDoc
cli-anything-altium --json --project path/to/Board.PrjPcb bom extract
cli-anything-altium --json backend status
```

### 3. Run Unit Test Suite (No Altium Installation Required)

```powershell
cd altium/agent-harness
python -m pytest -v
```

---

## 📂 Repository Structure

```text
altium-aiot-pcb-suite/
├── .agents/skills/              # 4-Phase Modular Embedded/AIoT PCB Agent Skills
├── skills/cli-anything-altium/  # Canonical CLI-Anything SKILL.md for agent discovery
├── altium/agent-harness/        # 100% HKUDS/CLI-Anything compatible Python CLI package
├── gates/                       # Deterministic Python phase-gate evaluators (Phase 3)
├── dashboard/                   # Visual HTML/JS DFM & BOM Audit Viewer (Phase 4)
├── examples/                    # End-to-end ESP32-S3 AIoT Sensor Node case study
└── docs/                        # Deep-dive architecture & upstream PR checklist
```

---

## 🗺️ Roadmap

- [x] **Phase 1 (MVP):** Repository scaffold, OLE2/ASCII Fast-Read Backend (`.PrjPcb`, `.OutJob`, `.SchDoc`, `.PcbDoc`), BOM extractor, Click CLI (`--json`), Stateful REPL (`ReplSkin`), `SKILL.md`, and 30+ CI-ready unit tests.
- [ ] **Phase 2:** Native `X2.EXE` DelphiScript batch bridge for ERC/DRC verification & Gerber/NC Drill/BOM/CPL manufacturing exports.
- [ ] **Phase 3:** 4-Phase Embedded AIoT PCB-Skills (`.agents/skills/`) + Deterministic Gate Toolkit (`gates/gate_runner.py`).
- [ ] **Phase 4:** ESP32-S3 AIoT Sensor Node reference hardware, interactive Web DFM Audit Dashboard, and upstream PR to `HKUDS/CLI-Anything`.

---

## 📜 License & Attribution

Released under the [MIT License](LICENSE). See [NOTICE](NOTICE) for third-party architectural attributions (`HKUDS/CLI-Anything`, `daishuge/pcb-skill`, `Keitark/pcba-design-skills`, and `ChengminLi/AI-PCB-layout`).
