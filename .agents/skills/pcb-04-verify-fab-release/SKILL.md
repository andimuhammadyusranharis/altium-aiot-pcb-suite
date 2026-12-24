---
name: pcb-04-verify-fab-release
description: >-
  Phase 4 Verification & Fabrication Release Skill for Altium Designer. Use when
  running final ERC/DRC sign-off and validating Gerber X2, NC Drill, BOM, and
  Pick-and-Place (CPL) deliverables for PCBA manufacturing.
---

# Phase 4: Final DRC Sign-off & PCBA Manufacturing Release

1. Inspect `.OutJob` configuration with `cli-anything-altium --json project outjobs`.
2. Execute ERC/DRC verification and confirm `0` critical/error violations.
3. Export and validate complete JLCPCB package (`Gerbers.zip`, `NC Drill`, `BOM.csv`, `CPL.csv`, and `Schematic.pdf`).
