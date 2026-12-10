# SPDX-License-Identifier: Apache-2.0
"""Refuse silent overwrite of persisted demo artifacts."""

from __future__ import annotations

from pathlib import Path


class ArtifactExistsError(FileExistsError):
    """An on-disk artifact would be overwritten."""


def refuse_overwrite(path: Path, *, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise ArtifactExistsError(
            f"refusing to overwrite {path}; pass --overwrite or use a different output directory"
        )


def refuse_any_exist(paths: list[Path], *, overwrite: bool) -> None:
    existing = [p for p in paths if p.exists()]
    if existing and not overwrite:
        names = ", ".join(str(p) for p in existing[:4])
        extra = f" (+{len(existing) - 4} more)" if len(existing) > 4 else ""
        raise ArtifactExistsError(
            f"refusing to overwrite existing artifacts: {names}{extra}; pass --overwrite"
        )