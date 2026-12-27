"""Altium Designer executable (`X2.EXE`) discovery and DelphiScript batch runner.

Supports two execution topologies on Windows:
1. **Live Attached Mode (`X2.EXE` already running):** Dispatches `-RScriptingSystem:RunScript`
   to the active Altium Designer instance (~1–2s latency) without closing the user's GUI,
   polling for the atomic JSON output file produced by the DelphiScript.
2. **Cold-Start Batch Mode (`X2.EXE` not running):** Launches `X2.EXE`, executes the
   script with optional `TerminateWithExitCode(0)` auto-close, and collects the JSON result.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any


DEFAULT_WINDOWS_ALTIUM_ROOTS = (
    Path(r"C:\Program Files\Altium"),
    Path(r"C:\Program Files (x86)\Altium"),
)


def find_altium_executable(explicit_path: str | None = None) -> str | None:
    """Locate `X2.EXE` via explicit path, `ALTIUM_EXE` env, PATH, or standard install dirs."""
    candidates: list[Path] = []
    if explicit_path:
        candidates.append(Path(explicit_path))
    env_exe = os.environ.get("ALTIUM_EXE")
    if env_exe:
        candidates.append(Path(env_exe))

    which_hit = shutil.which("X2.EXE") or shutil.which("X2")
    if which_hit:
        candidates.append(Path(which_hit))

    for root in DEFAULT_WINDOWS_ALTIUM_ROOTS:
        if root.is_dir():
            ad_dirs = sorted(
                (d for d in root.iterdir() if d.is_dir() and d.name.upper().startswith("AD")),
                key=lambda p: p.name,
                reverse=True,
            )
            for ad_dir in ad_dirs:
                candidates.append(ad_dir / "X2.EXE")

    for candidate in candidates:
        try:
            if candidate.is_file():
                return str(candidate.resolve())
        except OSError:
            continue
    return None


def detect_version_tag(exe_path: str | None) -> str | None:
    """Infer Altium Designer release tag (e.g., `AD24`) from executable directory."""
    if not exe_path:
        return None
    parent_name = Path(exe_path).parent.name
    if parent_name.upper().startswith("AD"):
        return parent_name.upper()
    return "Unknown"


def is_altium_process_running() -> bool:
    """Return True if an `X2.EXE` process is currently active on Windows."""
    if platform.system().lower() != "windows":
        return False
    try:
        proc = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq X2.EXE", "/NH"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        return "x2.exe" in (proc.stdout or "").lower()
    except (OSError, subprocess.SubprocessError):
        return False


def backend_status(explicit_path: str | None = None) -> dict[str, Any]:
    """Return machine-readable status of the local Altium Designer backend."""
    exe = find_altium_executable(explicit_path)
    running = is_altium_process_running() if exe else False
    return {
        "available": exe is not None,
        "executable": exe,
        "version_tag": detect_version_tag(exe),
        "platform": platform.system(),
        "running_instance_detected": running,
        "fast_read_ole2_ready": True,
        "headless_scripting_phase": "active" if exe else "not-installed",
    }


def build_run_script_args(
    project_path: str,
    proc_name: str,
    *,
    unit_name: str | None = None,
    explicit_exe: str | None = None,
) -> list[str]:
    """Build deterministic `X2.EXE -RScriptingSystem:RunScript(...)` argv list."""
    exe = find_altium_executable(explicit_exe)
    if not exe:
        raise RuntimeError(
            "Altium Designer executable (X2.EXE) not found. "
            "Install Altium Designer or set the ALTIUM_EXE environment variable."
        )
    resolved_project = str(Path(project_path).resolve())
    if not proc_name or not proc_name.strip():
        raise ValueError("proc_name must not be empty")
    clean_proc = proc_name.strip()
    if unit_name and ">" not in clean_proc:
        clean_unit = unit_name if unit_name.lower().endswith(".pas") else f"{unit_name}.pas"
        target_proc = f"{clean_unit}>{clean_proc}"
    else:
        target_proc = clean_proc

    script_arg = (
        f'-RScriptingSystem:RunScript(ProjectName="{resolved_project}"|ProcName="{target_proc}")'
    )
    return [exe, script_arg]


def _try_read_completed_json(result_path: Path) -> dict[str, Any] | None:
    """Attempt to read and parse *result_path* once the DelphiScript closes the file."""
    if not result_path.is_file():
        return None
    try:
        raw = result_path.read_text(encoding="utf-8", errors="replace").strip()
        if not raw or not raw.endswith("}"):
            return None
        parsed = json.loads(raw)
        if isinstance(parsed, dict) and parsed.get("completed") is True:
            return parsed
    except (OSError, json.JSONDecodeError):
        return None
    return None


def execute_batch_job(
    prjscr_path: str | os.PathLike[str],
    *,
    proc_name: str,
    result_json_path: str | os.PathLike[str],
    unit_name: str | None = None,
    timeout_sec: float = 120.0,
    poll_interval_sec: float = 0.25,
    explicit_exe: str | None = None,
) -> dict[str, Any]:
    """Invoke `X2.EXE` with a `.PrjScr` routine and wait for `result_json_path`."""
    argv = build_run_script_args(
        str(prjscr_path),
        proc_name,
        unit_name=unit_name,
        explicit_exe=explicit_exe,
    )
    result_file = Path(result_json_path).resolve()
    if result_file.exists():
        result_file.unlink()

    was_running = is_altium_process_running()
    started_at = time.monotonic()
    popen_target: str | list[str] = (
        f'"{argv[0]}" {argv[1]}' if platform.system().lower() == "windows" else argv
    )
    proc = subprocess.Popen(
        popen_target,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    deadline = started_at + max(1.0, float(timeout_sec))
    payload: dict[str, Any] | None = None

    while time.monotonic() < deadline:
        payload = _try_read_completed_json(result_file)
        if payload is not None:
            break
        # If cold-started and process exited without writing result.json, give 1 final check
        if not was_running and proc.poll() is not None:
            time.sleep(min(0.2, poll_interval_sec))
            payload = _try_read_completed_json(result_file)
            break
        time.sleep(poll_interval_sec)

    elapsed_ms = round((time.monotonic() - started_at) * 1000.0, 1)

    if payload is None:
        if not was_running and proc.poll() is None:
            proc.terminate()
        raise RuntimeError(
            f"Altium batch job '{proc_name}' did not produce '{result_file.name}' "
            f"within {timeout_sec}s (mode={'attached-instance' if was_running else 'cold-start'})."
        )

    # Reap launcher child handle cleanly if it already exited
    if proc.poll() is not None:
        proc.communicate()

    payload["execution_mode"] = "attached-instance" if was_running else "cold-start"
    payload["elapsed_ms"] = elapsed_ms
    payload["command"] = argv
    return payload
