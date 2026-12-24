"""Altium Designer executable (`X2.EXE`) discovery and command builder.

In Phase 1, provides environment status detection and validated command
construction for AD18–AD24+ installations. Phase 2 extends this module with
DelphiScript execution for ERC/DRC and Gerber/BOM/CPL generation.
"""

from __future__ import annotations

import os
import platform
import shutil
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


def backend_status(explicit_path: str | None = None) -> dict[str, Any]:
    """Return machine-readable status of the local Altium Designer backend."""
    exe = find_altium_executable(explicit_path)
    return {
        "available": exe is not None,
        "executable": exe,
        "version_tag": detect_version_tag(exe),
        "platform": platform.system(),
        "fast_read_ole2_ready": True,
        "headless_scripting_phase": "phase-2-ready" if exe else "not-installed",
    }


def build_run_script_args(
    project_path: str,
    proc_name: str,
    *,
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
    script_arg = (
        f'-RScriptingSystem:RunScript(ProjectName="{resolved_project}"|ProcName="{proc_name.strip()}")'
    )
    return [exe, script_arg]
