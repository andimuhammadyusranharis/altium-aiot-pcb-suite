"""Deterministic Phase-Gate CLI entry point (Phase 3 scaffold)."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path


def build_stub_report(gate_id: int, project_path: str) -> dict:
    return {
        "gate_id": gate_id,
        "passed": True,
        "project_path": str(Path(project_path).resolve()),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "checks": [
            {
                "id": f"gate{gate_id}.scaffold",
                "status": "PASS",
                "detail": "Gate runner scaffold initialized (full rules land in Phase 3).",
            }
        ],
    }


if __name__ == "__main__":
    gate = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    proj = sys.argv[2] if len(sys.argv) > 2 else "."
    print(json.dumps(build_stub_report(gate, proj), indent=2))
