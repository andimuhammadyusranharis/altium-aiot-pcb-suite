# `cli-anything-altium`

Paket *Agent-Native CLI Harness* untuk **Altium Designer** (`.PrjPcb`, `.OutJob`, `.SchDoc`, `.PcbDoc`, ekstraksi BOM JLCPCB, *preflight check* DFM, serta pendeteksi engine `X2.EXE` AD24).

## Perintah Utama

```bash
cli-anything-altium --json backend status
cli-anything-altium --json --project Board.PrjPcb project info
cli-anything-altium --json schematic list-components MCU.SchDoc
cli-anything-altium --json pcb board-info Layout.PcbDoc
cli-anything-altium --json --project Board.PrjPcb bom extract
cli-anything-altium --json --project Board.PrjPcb bom export-jlcpcb -o BOM_JLCPCB.csv
cli-anything-altium --json --project Board.PrjPcb verify preflight
```
