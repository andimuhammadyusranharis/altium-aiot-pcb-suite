---
name: cli-anything-altium
description: >-
  Agent-native CLI for Altium Designer (.PrjPcb, .SchDoc, .PcbDoc, .OutJob).
  Use when inspecting Altium schematics, PCB layouts, footprints, nets, design rules,
  extracting JLCPCB BOMs, running DFM preflight checks, or querying AD24 X2.EXE status.
---

# cli-anything-altium Skill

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

### 2. Fast-Read Schematic Inspection (`.SchDoc` — OLE2 Binary & ASCII)
```bash
cli-anything-altium --json schematic inspect MCU.SchDoc
cli-anything-altium --json schematic list-components --pins MCU.SchDoc
cli-anything-altium --json schematic list-nets MCU.SchDoc
```

### 3. Fast-Read PCB Layout & DFM Inspection (`.PcbDoc` — OLE2 Binary & ASCII)
```bash
cli-anything-altium --json pcb board-info Board.PcbDoc
cli-anything-altium --json pcb list-footprints Board.PcbDoc
cli-anything-altium --json pcb list-nets Board.PcbDoc
cli-anything-altium --json pcb list-rules Board.PcbDoc
```

### 4. BOM Extraction, JLCPCB Export & Preflight Verification
```bash
cli-anything-altium --json --project ESP32_Node.PrjPcb bom extract
cli-anything-altium --json --project ESP32_Node.PrjPcb bom export-jlcpcb -o BOM_JLCPCB.csv
cli-anything-altium --json --project ESP32_Node.PrjPcb verify preflight
cli-anything-altium --json verify parse-drc "Design Rule Check - Board.rpt"
```

## Safety Rules for Agents
- Never write raw bytes directly to binary `.SchDoc` or `.PcbDoc` files; use `cli-anything-altium` read-only inspection commands and Altium DelphiScript batch execution.
- Always inspect `warnings` in `bom extract` and `hand_solder_warnings` in `pcb list-footprints` before clearing a design gate.
