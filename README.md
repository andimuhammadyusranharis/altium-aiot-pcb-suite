# ⚡ Altium AIoT PCB Suite (`cli-anything-altium` + Phase-Gated PCB Skills)

<p align="center">
  <img src="https://img.shields.io/badge/python-%E2%89%A53.10-blue?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Altium_Designer-AD18--AD24+-A5915F?logo=altiumdesigner&logoColor=white" alt="Altium Designer">
  <img src="https://img.shields.io/badge/CLI--Anything-Agent--Native-00CED1" alt="CLI-Anything">
  <img src="https://img.shields.io/badge/output-JSON_%2B_Stateful_REPL-blueviolet" alt="JSON + REPL">
  <img src="https://img.shields.io/badge/version-v0.2.0-orange" alt="Version">
  <img src="https://img.shields.io/badge/tests-63_passing-brightgreen" alt="Tests">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="MIT License">
</p>

> **Menjembatani AI Coding Agent dengan Perangkat Lunak Desain PCB Industri (Altium Designer)**  
> Menggabungkan *command-line harness* deterministik **`cli-anything-altium`** (berstandar [`HKUDS/CLI-Anything`](https://github.com/HKUDS/CLI-Anything)) dengan **4-Phase Evidence-Gated Embedded/AIoT PCB Design Skills** (ESP32 / STM32 / Sensor Node).

---

## 🎯 Gambaran Umum

Mayoritas *AI Agent Skill* desain PCB *open-source* saat ini hanya mendukung perangkat lunak berbasis file teks biasa, sehingga **Altium Designer**—standar utama industri *Embedded Systems*—belum memiliki antarmuka CLI deterministik yang ramah bagi AI Agent di ekosistem `CLI-Anything`.

**Altium AIoT PCB Suite** menjawab celah tersebut melalui **Arsitektur Dual-Layer**:
1. **⚡ Fast-Read Binary/INI Backend (`<50 ms`, Tanpa Membuka GUI):** Membaca struktur `.PrjPcb`, `.OutJob`, serta *stream* biner **MS-CFB (OLE2)** di dalam `.SchDoc` dan `.PcbDoc` secara *read-only* menggunakan Python (`olefile`)—bebas risiko file *corrupt*, langsung mengekspor **BOM & CPL Pick-and-Place JLCPCB**, dan 100% dapat diuji di server CI tanpa lisensi Altium.
2. **🔧 Native `X2.EXE` Batch DelphiScript Bridge:** Menggerakkan engine asli Altium Designer (`AD24`+) melalui generator otomatis `.PrjScr` + DelphiScript (`.pas`) untuk kompilasi **ERC (`DM_Compile`)**, **DRC (`PCB:RunDesignRuleCheck`)**, serta ekspor **Gerber X2, NC Drill, OutJob, & PDF Skematik**—baik dalam mode *Cold-Start* maupun menempel langsung ke sesi AD24 yang sedang terbuka (*Live Attached Mode*) tanpa menutup jendela kerja Anda.
3. **🛡️ 4-Phase Deterministic Gate Engine (`gates/`):** Memisahkan penalaran LLM (`.agents/skills/`) dari verifikasi *engineering* deterministik (`exit_code == 0` + `gate_report.json`).

---

## 🏗️ Arsitektur Sistem

```mermaid
flowchart TD
    Agent["AI Coding Agent (Antigravity / Claude Code / Codex / Cursor)"] --> Skills["Modular PCB-Skills (.agents/skills/)"]
    Skills --> Gates["Deterministic Gate Engine (gates/gate_runner.py)"]
    Gates -->|"Invoke --json"| CLI["cli-anything-altium v0.2.0 (Click + ReplSkin)"]
    CLI -->|"Fast Read (<50ms, olefile + INI)"| Files[".PrjPcb / .SchDoc / .PcbDoc / .OutJob"]
    CLI -->|"Batch DelphiScript (.PrjScr + .pas)"| AD24["Altium Designer 24 (X2.EXE)"]
    AD24 --> Fab["Gerber X2, NC Drill, BOM.csv, CPL.csv, PDF, DRC.json"]
    Gates -->|"gate_report.json"| Dash["Web DFM & BOM Audit Dashboard (HTML/JS)"]
```

---

## ✨ Fitur Utama (Fase 1 & Fase 2 Aktif)

* **Manajemen Proyek Stateful (`.PrjPcb` & `.OutJob`):** Membuat, membuka, menambah/menghapus dokumen, mengubah parameter proyek dengan riwayat *undo/redo* (`session undo` / `session redo`) dan *exclusive file locking*.
* **Inspeksi Skematik & PCB Cepat (`<50 ms`):** Ekstraksi komponen, pin, *power port*, *net label*, *footprint*, nomor komponen **LCSC / MPN**, dimensi board (`mm`), cek ukuran prototipe (`≤ 100 × 100 mm`), *Design Rules*, dan peringatan SMD kecil (`<0603`).
* **Ekspor Langsung BOM & Pick-and-Place (CPL) JLCPCB:** Mengekspor CSV 4 kolom **BOM JLCPCB** dari skematik serta CSV 5 kolom **CPL Pick-and-Place JLCPCB** langsung dari `.PcbDoc` lengkap dengan opsi koreksi rotasi *footprint* (`--offset SOT-223=180`).
* **Jembatan Otomasi `X2.EXE` DelphiScript (`verify erc/drc` & `export`):**
  * Kompilasi proyek & ekstraksi pesan *Messages Panel* (`verify erc`) serta pengecekan pelanggaran layout PCB (`verify drc`).
  * Auto-generator `.OutJob` & eksekusi batch untuk `export gerber` (dengan opsi pengemas `--zip`), `export drill`, `export pickplace`, `export pdf-schematic`, dan `export outjob`.
  * Mendukung flag `--emit-script-only` untuk menginspeksi bundel `.PrjScr` + `.pas` + `.OutJob` sebelum dijalankan di Altium.

---

## 🚀 Panduan Cepat (*Quick Start*)

### 1. Instalasi `cli-anything-altium` (Mode Editable)

```powershell
cd altium/agent-harness
python -m pip install -e ".[dev]"
```

### 2. Contoh Penggunaan CLI & Mode REPL

```powershell
# Masuk ke mode interaktif Stateful REPL
cli-anything-altium

# Cek status instalasi Altium Designer (X2.EXE) & deteksi instance aktif
cli-anything-altium --json backend status

# Fase 1: Fast-Read Inspeksi, Preflight DFM, & Ekspor BOM/CPL JLCPCB (<50 ms)
cli-anything-altium --json -p Board.PrjPcb project info
cli-anything-altium --json -p Board.PrjPcb verify preflight
cli-anything-altium --json -p Board.PrjPcb bom export-jlcpcb -o BOM_JLCPCB.csv
cli-anything-altium --json -p Board.PrjPcb export cpl-jlcpcb -o CPL_JLCPCB.csv --offset SOT-223=180

# Fase 2: Eksekusi Native Engine Altium Designer 24 (X2.EXE Batch DelphiScript)
cli-anything-altium --json -p Board.PrjPcb verify erc
cli-anything-altium --json -p Board.PrjPcb verify drc
cli-anything-altium --json -p Board.PrjPcb export gerber --zip Gerbers_JLCPCB.zip
cli-anything-altium --json -p Board.PrjPcb export pdf-schematic
```

### 3. Menjalankan Contoh Proyek (`ESP32-S3 AIoT Sensor Node`)

```powershell
python examples/esp32s3-aiot-sensor-node/build_demo_project.py
cli-anything-altium --json -p examples/esp32s3-aiot-sensor-node/hardware/ESP32S3_SensorNode.PrjPcb export cpl-jlcpcb -o examples/esp32s3-aiot-sensor-node/fab_release_jlcpcb/CPL_JLCPCB.csv
```

### 4. Menjalankan Pengujian Otomatis (`pytest`)

```powershell
cd altium/agent-harness
python -m pytest -v
```

---

## 📂 Struktur Direktori Repositori

```text
altium-aiot-pcb-suite/
├── .agents/skills/              # 4-Phase Modular Embedded/AIoT PCB Agent Skills
├── skills/cli-anything-altium/  # SKILL.md kanonik untuk penemuan otomatis oleh AI Agent
├── altium/agent-harness/        # Paket Python CLI (100% kompatibel dengan HKUDS/CLI-Anything)
├── gates/                       # Evaluator gerbang verifikasi deterministik (Fase 3)
├── dashboard/                   # Web UI Viewer untuk laporan audit DFM & BOM (Fase 4)
├── examples/                    # Studi kasus end-to-end board ESP32-S3 AIoT Sensor Node
└── docs/                        # Dokumentasi arsitektur mendalam & checklist PR upstream
```

---

## 🗺️ Peta Jalan Pengembangan (*Roadmap*)

- [x] **Fase 1 (MVP):** Struktur repositori, *Fast-Read OLE2/ASCII Backend* (`.PrjPcb`, `.OutJob`, `.SchDoc`, `.PcbDoc`), ekstraktor BOM JLCPCB, *preflight DFM*, Click CLI (`--json`), Stateful REPL (`ReplSkin`), `SKILL.md`, dan unit tests.
- [x] **Fase 2:** Jembatan *batch* DelphiScript `X2.EXE` Altium Designer (`verify erc`, `verify drc`, `export gerber/drill/pickplace/pdf-schematic/outjob`), eksportir langsung `CPL_JLCPCB.csv` dengan koreksi rotasi, serta pengemas `Gerbers.zip`.
- [ ] **Fase 3:** Aturan penuh 4-Phase Embedded AIoT PCB-Skills (`.agents/skills/`) + Deterministic Gate Toolkit (`gates/gate_runner.py`).
- [ ] **Fase 4:** Desain referensi hardware penuh ESP32-S3 AIoT Sensor Node, Web DFM Audit Dashboard interaktif, dan *Pull Request* ke `HKUDS/CLI-Anything`.

---

## 📜 Lisensi & Atribusi

Dirilis di bawah [MIT License](LICENSE). Lihat file [NOTICE](NOTICE) untuk daftar atribusi dan inspirasi arsitektur proyek *open-source* terkait (`HKUDS/CLI-Anything`, `daishuge/pcb-skill`, `Keitark/pcba-design-skills`, dan `ChengminLi/AI-PCB-layout`).
