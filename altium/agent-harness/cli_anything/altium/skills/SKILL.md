---
name: cli-anything-altium
description: >-
  Agent-native CLI for Altium Designer (.PrjPcb, .SchDoc, .PcbDoc, .OutJob).
  Use when inspecting Altium schematics, PCB layouts, footprints, nets, design rules,
  extracting JLCPCB BOM & CPL Pick-and-Place CSVs, running ERC/DRC or DFM preflight,
  and exporting Gerber X2, NC Drill, or Schematic PDFs via X2.EXE.
---

# cli-anything-altium Skill (v0.2.0)

Always pass `--json` when calling `cli-anything-altium` from an AI agent for deterministic JSON parsing.

## Core Commands

### 1. Backend & Project Management (`.PrjPcb` / `.OutJob`)
```bash
cli-anything-altium --json backend status
cli-anything-altium --json project new --name ESP32_Node --doc MCU.SchDoc --doc Board.PcbDoc -o ESP32_Node.PrjPcb
cli-anything-altium --json --project ESP32_Node.PrjPcb project info
cli-anything-altium --json --project ESP32_Node.PrjPcb project documents --kind schematic
cli-anything-altium --json --project ESP32_Node.PrjPcb project set-param Revision v1.0
cli-anything-altium --json project outjob Release.OutJob
```

### 2. Fast-Read Schematic & PCB Inspection (`<50 ms`, No GUI Required)
```bash
cli-anything-altium --json schematic inspect MCU.SchDoc
cli-anything-altium --json schematic list-components --pins MCU.SchDoc
cli-anything-altium --json schematic list-nets MCU.SchDoc
cli-anything-altium --json pcb board-info Board.PcbDoc
cli-anything-altium --json pcb list-footprints Board.PcbDoc
cli-anything-altium --json pcb list-nets Board.PcbDoc
cli-anything-altium --json pcb list-rules Board.PcbDoc
```

### 3. Direct JLCPCB BOM & Pick-and-Place CPL Export (`<50 ms`, No GUI Required)
```bash
cli-anything-altium --json --project ESP32_Node.PrjPcb bom extract
cli-anything-altium --json --project ESP32_Node.PrjPcb bom export-jlcpcb -o BOM_JLCPCB.csv
cli-anything-altium --json --project ESP32_Node.PrjPcb export cpl-jlcpcb -o CPL_JLCPCB.csv
# Apply footprint rotation offset corrections for JLCPCB SMT assembly:
cli-anything-altium --json export cpl-jlcpcb Board.PcbDoc -o CPL_JLCPCB.csv --offset SOT-223=180
```

### 4. Verification (Fast-Read Preflight + Native `X2.EXE` ERC/DRC)
```bash
cli-anything-altium --json --project ESP32_Node.PrjPcb verify preflight
cli-anything-altium --json --project ESP32_Node.PrjPcb verify erc
cli-anything-altium --json --project ESP32_Node.PrjPcb verify drc
cli-anything-altium --json verify parse-drc "Design Rule Check - Board.rpt"
# Emit inspectable .PrjScr + .pas bundle without launching X2.EXE:
cli-anything-altium --json --project ESP32_Node.PrjPcb verify drc --script-dir ./scripts --emit-script-only
```

### 5. Native `X2.EXE` Fabrication & Schematic PDF Batch Exports
```bash
cli-anything-altium --json --project ESP32_Node.PrjPcb export outjob
cli-anything-altium --json --project ESP32_Node.PrjPcb export gerber --zip Gerbers_JLCPCB.zip
cli-anything-altium --json --project ESP32_Node.PrjPcb export drill
cli-anything-altium --json --project ESP32_Node.PrjPcb export pickplace
cli-anything-altium --json --project ESP32_Node.PrjPcb export pdf-schematic
cli-anything-altium --json export zip-gerbers "./Fabrication Outputs" -o Gerbers_JLCPCB.zip
```

## Safety Rules for Agents
- Never write raw bytes directly to binary `.SchDoc` or `.PcbDoc` files; use `cli-anything-altium` read-only inspection and `X2.EXE` DelphiScript batch commands.
- When Altium Designer (`X2.EXE`) is already open (`running_instance_detected: true` in `backend status`), `verify erc/drc` and `export *` attach to the live session automatically without closing the user's GUI.
