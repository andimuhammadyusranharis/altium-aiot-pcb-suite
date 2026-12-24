---
name: pcb-03-layout-dfm
description: >-
  Phase 3 PCB Layout & DFM Audit Skill for Altium Designer. Use with
  `cli-anything-altium --json pcb` to verify board dimensions, hand-solderable
  package sizes (>=0603), buck switching loops, RF antenna keepout, and JLCPCB rules.
---

# Phase 3: Layout, Power/RF Integrity & DFM Review

1. Run `cli-anything-altium --json pcb board-info <board.PcbDoc>` and `list-footprints`.
2. Check prototype envelope (`<= 100 x 100 mm`), passive packages (`>= 0603` for hand-soldering), and unbroken GND reference plane.
3. Verify tight switching-node loop on DC-DC converters and copper keepout under ESP32 PCB antenna.
