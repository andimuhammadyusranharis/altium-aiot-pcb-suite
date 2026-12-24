---
name: pcb-02-schematic-sourcing
description: >-
  Phase 2 Schematic Review & Component Sourcing Skill for Altium Designer. Use with
  `cli-anything-altium --json schematic` and `bom extract` to audit MCU decoupling,
  reset/boot circuits, I2C pull-ups, ESD protection, and LCSC/JLCPCB part numbers.
---

# Phase 2: Schematic Audit & Component Sourcing

1. Run `cli-anything-altium --json schematic list-components <sheet.SchDoc>` and `list-nets`.
2. Audit mandatory Embedded MCU protections:
   - 100nF decoupling capacitor per `VDD` pin + bulk capacitor on main 3.3V rail.
   - Explicit pull-ups on `I2C_SDA`/`I2C_SCL` and MCU reset (`NRST`/`EN`) RC delay network.
   - USB CC 5.1k resistors (for USB-C sink) and USBLC6/TVS ESD protection.
3. Run `cli-anything-altium --json --project <board.PrjPcb> bom extract` and verify every component has footprint + `LCSC` / `Manufacturer Part Number`.
