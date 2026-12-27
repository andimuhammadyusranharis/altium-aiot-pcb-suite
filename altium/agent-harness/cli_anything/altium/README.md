# `cli-anything-altium` (v0.2.0)

Paket *Agent-Native CLI Harness* untuk **Altium Designer** (`.PrjPcb`, `.OutJob`, `.SchDoc`, `.PcbDoc`, ekstraksi BOM & CPL JLCPCB, *preflight check* DFM, serta jembatan batch DelphiScript `X2.EXE` AD24 untuk ERC/DRC/Gerber/NC Drill/PDF).

## Perintah Utama

```bash
cli-anything-altium --json backend status
cli-anything-altium --json --project Board.PrjPcb project info
cli-anything-altium --json schematic list-components MCU.SchDoc
cli-anything-altium --json pcb board-info Layout.PcbDoc
cli-anything-altium --json --project Board.PrjPcb bom export-jlcpcb -o BOM_JLCPCB.csv
cli-anything-altium --json --project Board.PrjPcb export cpl-jlcpcb -o CPL_JLCPCB.csv
cli-anything-altium --json --project Board.PrjPcb verify preflight
cli-anything-altium --json --project Board.PrjPcb verify erc
cli-anything-altium --json --project Board.PrjPcb verify drc
cli-anything-altium --json --project Board.PrjPcb export gerber --zip Gerbers_JLCPCB.zip
cli-anything-altium --json --project Board.PrjPcb export pdf-schematic
```
