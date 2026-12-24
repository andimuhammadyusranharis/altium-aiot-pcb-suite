"""Altium `.PrjPcb` and `.OutJob` INI-style project parser and editor.

`.PrjPcb` and `.OutJob` are UTF-8/CP1252 INI-formatted files (`[Design]`,
`[Document1]`, `[Parameter1]`, `[OutputGroup1]`), making them 100% safe for
deterministic read/write operations with session undo/redo support.
"""

from __future__ import annotations

import copy
import os
from pathlib import Path
from typing import Any


DOC_KIND_BY_EXT = {
    ".schdoc": "schematic",
    ".pcbdoc": "pcb",
    ".outjob": "outjob",
    ".schlib": "schematic_library",
    ".pcblib": "pcb_library",
    ".intlib": "integrated_library",
    ".cam": "camtastic",
    ".bomdoc": "bom",
}


def classify_document_kind(rel_path: str) -> str:
    ext = Path(rel_path.replace("\\", "/")).suffix.lower()
    return DOC_KIND_BY_EXT.get(ext, "other")


def parse_ini_sections(text: str) -> list[tuple[str, list[tuple[str, str]]]]:
    """Parse an Altium INI file preserving section order and duplicate-safe keys."""
    sections: list[tuple[str, list[tuple[str, str]]]] = []
    current_name: str | None = None
    current_items: list[tuple[str, str]] = []

    for raw_line in text.lstrip("\ufeff").splitlines():
        line = raw_line.strip()
        if not line or line.startswith(";") or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            if current_name is not None:
                sections.append((current_name, current_items))
            current_name = line[1:-1].strip()
            current_items = []
            continue
        if "=" in line:
            key, val = line.split("=", 1)
            if current_name is None:
                current_name = "Global"
                current_items = []
            current_items.append((key.strip(), val.strip()))

    if current_name is not None:
        sections.append((current_name, current_items))
    return sections


def serialize_ini_sections(sections: list[tuple[str, list[tuple[str, str]]]]) -> str:
    """Serialize ordered INI sections back to standard Altium `.PrjPcb` text."""
    blocks: list[str] = []
    for sec_name, items in sections:
        lines = [f"[{sec_name}]"]
        for key, val in items:
            lines.append(f"{key}={val}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + "\n"


def create_project(
    name: str = "Untitled_Board",
    *,
    output_dir: str = "Project Outputs",
    parameters: dict[str, str] | None = None,
    documents: list[str] | None = None,
) -> dict[str, Any]:
    """Create an in-memory representation of a valid Altium `.PrjPcb` project."""
    sections: list[tuple[str, list[tuple[str, str]]]] = [
        (
            "Design",
            [
                ("Version", "1.0"),
                ("HierarchyMode", "0"),
                ("ChannelRoomNamingStyle", "0"),
                ("OutputPath", output_dir),
            ],
        )
    ]

    project_data: dict[str, Any] = {
        "name": name,
        "sections": sections,
    }
    for doc in documents or []:
        add_document(project_data, doc)
    for p_name, p_val in (parameters or {}).items():
        set_parameter(project_data, p_name, p_val)
    return project_data


def load_project(path: str | os.PathLike[str]) -> dict[str, Any]:
    """Load an Altium `.PrjPcb` file into a structured dictionary."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"Altium project file not found: {file_path}")
    raw_bytes = file_path.read_bytes()
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw_bytes.decode("cp1252", errors="replace")

    sections = parse_ini_sections(text)
    return {
        "name": file_path.stem,
        "base_dir": str(file_path.resolve().parent),
        "sections": sections,
    }


def save_project(project_data: dict[str, Any], path: str | os.PathLike[str]) -> dict[str, Any]:
    """Save an in-memory `.PrjPcb` model to disk."""
    target = Path(path).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    text = serialize_ini_sections(project_data.get("sections", []))
    target.write_text(text, encoding="utf-8")
    project_data["name"] = target.stem
    project_data["base_dir"] = str(target.parent)
    return {
        "saved": True,
        "path": str(target),
        "size_bytes": target.stat().st_size,
    }


def clone_project(project_data: dict[str, Any]) -> dict[str, Any]:
    return copy.deepcopy(project_data)


def list_documents(
    project_data: dict[str, Any],
    *,
    kind: str | None = None,
) -> list[dict[str, Any]]:
    """Extract all `[DocumentN]` entries from a loaded `.PrjPcb`."""
    base_dir = Path(project_data["base_dir"]) if project_data.get("base_dir") else None
    docs: list[dict[str, Any]] = []
    for sec_name, items in project_data.get("sections", []):
        if not sec_name.lower().startswith("document"):
            continue
        item_map = dict(items)
        rel_path = item_map.get("DocumentPath", "")
        if not rel_path:
            continue
        doc_kind = classify_document_kind(rel_path)
        if kind and doc_kind != kind.lower():
            continue
        norm_rel = rel_path.replace("\\", "/")
        resolved: str | None = None
        exists = False
        if base_dir is not None:
            candidate = (base_dir / Path(norm_rel)).resolve()
            resolved = str(candidate)
            exists = candidate.is_file()
        docs.append(
            {
                "section": sec_name,
                "relative_path": rel_path,
                "kind": doc_kind,
                "annotation_enabled": item_map.get("AnnotationEnabled", "1") == "1",
                "resolved_path": resolved,
                "exists": exists,
            }
        )
    return docs


def get_parameters(project_data: dict[str, Any]) -> dict[str, str]:
    """Extract all `[ParameterN]` key-value pairs from a `.PrjPcb`."""
    params: dict[str, str] = {}
    for sec_name, items in project_data.get("sections", []):
        if not sec_name.lower().startswith("parameter"):
            continue
        item_map = dict(items)
        name = item_map.get("Name")
        if name:
            params[name] = item_map.get("Value", "")
    return params


def set_parameter(project_data: dict[str, Any], name: str, value: str) -> dict[str, str]:
    """Create or update a `[ParameterN]` entry in *project_data*."""
    if not name or not name.strip():
        raise ValueError("Parameter name must not be empty")
    clean_name = name.strip()
    sections: list[tuple[str, list[tuple[str, str]]]] = project_data.setdefault("sections", [])

    max_idx = 0
    for idx, (sec_name, items) in enumerate(sections):
        if sec_name.lower().startswith("parameter"):
            suffix = sec_name[len("parameter"):]
            if suffix.isdigit():
                max_idx = max(max_idx, int(suffix))
            item_map = dict(items)
            if item_map.get("Name") == clean_name:
                new_items = [
                    (k, value if k == "Value" else v) for k, v in items
                ]
                if "Value" not in item_map:
                    new_items.append(("Value", value))
                sections[idx] = (sec_name, new_items)
                return {"name": clean_name, "value": value, "updated": "existing"}

    new_sec = f"Parameter{max_idx + 1}"
    sections.append((new_sec, [("Name", clean_name), ("Value", value)]))
    return {"name": clean_name, "value": value, "updated": "created"}


def add_document(project_data: dict[str, Any], doc_rel_path: str) -> dict[str, Any]:
    """Register a document (`[DocumentN]`) in *project_data* if not already present."""
    clean_rel = doc_rel_path.strip()
    if not clean_rel:
        raise ValueError("Document path must not be empty")
    existing = list_documents(project_data)
    norm_target = clean_rel.replace("\\", "/").lower()
    for doc in existing:
        if doc["relative_path"].replace("\\", "/").lower() == norm_target:
            raise ValueError(f"Document already registered in project: {clean_rel}")

    sections: list[tuple[str, list[tuple[str, str]]]] = project_data.setdefault("sections", [])
    max_idx = 0
    for sec_name, _ in sections:
        if sec_name.lower().startswith("document"):
            suffix = sec_name[len("document"):]
            if suffix.isdigit():
                max_idx = max(max_idx, int(suffix))

    new_sec = f"Document{max_idx + 1}"
    sections.append(
        (
            new_sec,
            [
                ("DocumentPath", clean_rel),
                ("AnnotationEnabled", "1"),
            ],
        )
    )
    return {
        "section": new_sec,
        "relative_path": clean_rel,
        "kind": classify_document_kind(clean_rel),
    }


def remove_document(project_data: dict[str, Any], doc_rel_path: str) -> bool:
    """Remove a `[DocumentN]` entry matching *doc_rel_path*."""
    norm_target = doc_rel_path.strip().replace("\\", "/").lower()
    sections = project_data.get("sections", [])
    kept: list[tuple[str, list[tuple[str, str]]]] = []
    removed = False
    for sec_name, items in sections:
        if sec_name.lower().startswith("document"):
            rel = dict(items).get("DocumentPath", "").replace("\\", "/").lower()
            if rel == norm_target:
                removed = True
                continue
        kept.append((sec_name, items))
    project_data["sections"] = kept
    return removed


def project_info(project_data: dict[str, Any]) -> dict[str, Any]:
    """Summarize `.PrjPcb` structure, counts by document type, and parameters."""
    docs = list_documents(project_data)
    params = get_parameters(project_data)
    counts: dict[str, int] = {}
    for doc in docs:
        counts[doc["kind"]] = counts.get(doc["kind"], 0) + 1

    output_path = ""
    for sec_name, items in project_data.get("sections", []):
        if sec_name.lower() == "design":
            output_path = dict(items).get("OutputPath", "")
            break

    return {
        "project_name": project_data.get("name", ""),
        "base_dir": project_data.get("base_dir"),
        "output_path": output_path,
        "total_documents": len(docs),
        "document_counts": counts,
        "documents": docs,
        "parameters": params,
    }


def parse_outjob(path: str | os.PathLike[str]) -> dict[str, Any]:
    """Inspect an Altium `.OutJob` file for configured fabrication/assembly outputs."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"OutJob file not found: {file_path}")
    raw_bytes = file_path.read_bytes()
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw_bytes.decode("cp1252", errors="replace")

    sections = parse_ini_sections(text)
    outputs: list[dict[str, Any]] = []
    for sec_name, items in sections:
        if not sec_name.lower().startswith("outputgroup"):
            continue
        item_map = dict(items)
        idx = 1
        while f"OutputType{idx}" in item_map or f"OutputName{idx}" in item_map:
            outputs.append(
                {
                    "group": item_map.get("Name", sec_name),
                    "index": idx,
                    "name": item_map.get(f"OutputName{idx}", ""),
                    "type": item_map.get(f"OutputType{idx}", ""),
                    "document": item_map.get(f"OutputDocumentPath{idx}", ""),
                    "variant": item_map.get(f"OutputVariantName{idx}", "[No Variations]"),
                    "enabled": item_map.get(f"OutputEnabled{idx}", "1") != "0",
                }
            )
            idx += 1

    return {
        "path": str(file_path.resolve()),
        "name": file_path.stem,
        "total_outputs": len(outputs),
        "outputs": outputs,
    }
