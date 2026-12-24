# ⚡ Altium AIoT PCB Suite (`cli-anything-altium` + Phase-Gated PCB Skills)

<p align="center">
  <img src="https://img.shields.io/badge/python-%E2%89%A53.10-blue?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Altium_Designer-AD18--AD24+-A5915F?logo=altiumdesigner&logoColor=white" alt="Altium Designer">
  <img src="https://img.shields.io/badge/CLI--Anything-Agent--Native-00CED1" alt="CLI-Anything">
  <img src="https://img.shields.io/badge/output-JSON_%2B_Stateful_REPL-blueviolet" alt="JSON + REPL">
  <img src="https://img.shields.io/badge/tests-39_passing-brightgreen" alt="Tests">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="MIT License">
</p>

> **Menjembatani AI Coding Agent dengan Perangkat Lunak Desain PCB Industri (Altium Designer)**  
> Menggabungkan *command-line harness* deterministik **`cli-anything-altium`** (berstandar [`HKUDS/CLI-Anything`](https://github.com/HKUDS/CLI-Anything)) dengan **4-Phase Evidence-Gated Embedded/AIoT PCB Design Skills** (ESP32 / STM32 / Sensor Node).

---

## 🎯 Gambaran Umum

Mayoritas *AI Agent Skill* desain PCB *open-source* saat ini hanya mendukung perangkat lunak berbasis file teks biasa, sehingga **Altium Designer**—standar utama industri *Embedded Systems*—belum memiliki antarmuka CLI deterministik yang ramah bagi AI Agent di ekosistem `CLI-Anything`.

**Altium AIoT PCB Suite** menjawab celah tersebut melalui **Arsitektur Dual-Layer**:
1. **⚡ Fast-Read Binary/INI Backend (`<50 ms`, Tanpa Membuka GUI):** Membaca struktur `.PrjPcb`, `.OutJob`, serta *stream* biner **MS-CFB (OLE2)** di dalam `.SchDoc` dan `.PcbDoc` secara *read-only* menggunakan Python (`olefile`)—bebas risiko file *corrupt* dan 100% dapat diuji di server CI tanpa lisensi Altium.
2. **🔧 Native `X2.EXE` Headless/Batch Engine (Fase 2):** Menggerakkan engine asli Altium Designer (`AD24`+) melalui skrip otomatis DelphiScript (`.pas` / `.PrjScr`) untuk kompilasi ERC/DRC serta ekspor paket manufaktur (Gerber X2, NC Drill, BOM & Pick-and-Place CPL JLCPCB, 3D STEP, dan PDF Skematik).
3. **🛡️ 4-Phase Deterministic Gate Engine (`gates/`):** Memisahkan penalaran LLM (`.agents/skills/`) dari verifikasi *engineering* deterministik (`exit_code == 0` + `gate_report.json`).

---

## 🏗️ Arsitektur Sistem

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

## ✨ Fitur Utama (Fase 1 MVP)

* **Manajemen Proyek Stateful (`.PrjPcb` & `.OutJob`):** Membuat, membuka, menambah/menghapus dokumen, mengubah parameter proyek dengan riwayat *undo/redo* (`session undo` / `session redo`) dan *exclusive file locking*.
* **Inspeksi Skematik Cepat (`.SchDoc` Biner OLE2 & ASCII):** Ekstraksi daftar komponen, pin, *power port* (`GND`, `+3V3`, `+5V`), *net label* (`I2C_SDA`, `I2C_SCL`), *footprint*, serta nomor komponen **LCSC / MPN**.
* **Inspeksi Layout PCB & DFM (`.PcbDoc` Biner OLE2 & ASCII):** Membaca dimensi fisik board (`mm`), verifikasi batas ukuran prototipe (`≤ 100 × 100 mm`), susunan *copper layer*, koordinat *footprint*, aturan desain (*Design Rules*), hingga peringatan komponen SMD kecil (`<0603`) yang sulit disolder tangan.
* **Konsolidasi & Ekspor BOM JLCPCB:** Menggabungkan komponen identik lintas *sheet* skematik, mendeteksi *designator* belum teranotasi (`?`) atau *footprint* kosong, dan mengekspor CSV 4 kolom standar perakitan **JLCPCB**.
* **Agent-Native Output (`--json`) & Interactive REPL:** Mendukung output JSON terstruktur untuk AI Agent sekaligus mode terminal interaktif menggunakan `ReplSkin`.

---

## 🚀 Panduan Cepat (*Quick Start*)

### 1. Instalasi `cli-anything-altium` (Mode Editable)

```powershell
cd altium/agent-harness
python -m pip install -e ".[dev]"
```

### 2. Contoh Penggunaan CLI & Mode REPL

```powershell
# Masuk ke mode interaktif Stateful REPL (ketik `help` atau `quit`)
cli-anything-altium

# Cek status deteksi instalasi lokal Altium Designer (X2.EXE)
cli-anything-altium --json backend status

# Inspeksi proyek, skematik, layout PCB, preflight DFM, dan ekspor BOM
cli-anything-altium --json --project path/ke/Board.PrjPcb project info
cli-anything-altium --json schematic list-components path/ke/MCU.SchDoc
cli-anything-altium --json schematic list-nets path/ke/MCU.SchDoc
cli-anything-altium --json pcb board-info path/ke/Layout.PcbDoc
cli-anything-altium --json pcb list-footprints path/ke/Layout.PcbDoc
cli-anything-altium --json --project path/ke/Board.PrjPcb verify preflight
cli-anything-altium --json --project path/ke/Board.PrjPcb bom export-jlcpcb -o BOM_JLCPCB.csv
```

### 3. Menjalankan Contoh Proyek (`ESP32-S3 AIoT Sensor Node`)

```powershell
python examples/esp32s3-aiot-sensor-node/build_demo_project.py
cli-anything-altium --json -p examples/esp32s3-aiot-sensor-node/hardware/ESP32S3_SensorNode.PrjPcb verify preflight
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

- [x] **Fase 1 (MVP):** Struktur repositori, *Fast-Read OLE2/ASCII Backend* (`.PrjPcb`, `.OutJob`, `.SchDoc`, `.PcbDoc`), ekstraktor BOM JLCPCB, *preflight DFM*, Click CLI (`--json`), Stateful REPL (`ReplSkin`), `SKILL.md`, contoh proyek ESP32-S3, dan 39 pengujian otomatis `pytest`.
- [ ] **Fase 2:** Jembatan *batch* DelphiScript `X2.EXE` Altium Designer untuk eksekusi ERC/DRC & ekspor manufaktur (Gerber X2, NC Drill, Pick-and-Place CPL, PDF Skematik).
- [ ] **Fase 3:** Aturan penuh 4-Phase Embedded AIoT PCB-Skills (`.agents/skills/`) + Deterministic Gate Toolkit (`gates/gate_runner.py`).
- [ ] **Fase 4:** Desain referensi hardware penuh ESP32-S3 AIoT Sensor Node, Web DFM Audit Dashboard interaktif, dan *Pull Request* ke `HKUDS/CLI-Anything`.

---

## 📜 Lisensi & Atribusi

Dirilis di bawah [MIT License](LICENSE). Lihat file [NOTICE](NOTICE) untuk daftar atribusi dan inspirasi arsitektur proyek *open-source* terkait (`HKUDS/CLI-Anything`, `daishuge/pcb-skill`, `Keitark/pcba-design-skills`, dan `ChengminLi/AI-PCB-layout`).
