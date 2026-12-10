# SPDX-License-Identifier: Apache-2.0
"""Atomic buyer state and JSONL trace (no admin token in files)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def append_trace(state_dir: str, event: dict[str, Any]) -> None:
    path = Path(state_dir) / "trace.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(event, sort_keys=True) + "\n"
    with path.open("a", encoding="utf-8") as f:
        f.write(line)


def write_trace_jsonl_gz(
    trace: list[dict[str, Any]],
    path: Path,
    *,
    demonstration_label: str | None = None,
) -> None:
    import gzip

    path.parent.mkdir(parents=True, exist_ok=True)
    chunks: list[bytes] = []
    for row in trace:
        payload = dict(row)
        if demonstration_label:
            payload["demonstration_label"] = demonstration_label
        chunks.append((json.dumps(payload, sort_keys=True) + "\n").encode("utf-8"))
    raw = b"".join(chunks)
    with gzip.GzipFile(path, "wb", mtime=0) as gz:
        gz.write(raw)


def load_trace(state_dir: str) -> list[dict[str, Any]]:
    path = Path(state_dir) / "trace.jsonl"
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def write_selector_state(state_dir: str, blob: str) -> None:
    atomic_write_text(Path(state_dir) / "selector_state.json", blob)


def read_selector_state(state_dir: str) -> str | None:
    path = Path(state_dir) / "selector_state.json"
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8")