# SPDX-License-Identifier: Apache-2.0
"""Pinned upstream NANDA Town tree for adoption packaging (D5)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = ROOT / "upstream" / "nandatown"
PIN = "e0f62125057dbbcf87d4c07c34f458e0656ae480"
NOTICES = ROOT / "THIRD_PARTY_NOTICES.md"


def _git(*args: str) -> str:
    return subprocess.check_output(["git", "-C", str(UPSTREAM), *args], text=True).strip()


@pytest.fixture(scope="module")
def upstream_tree() -> Path:
    if not UPSTREAM.is_dir():
        pytest.skip(f"upstream/nandatown absent at {UPSTREAM}")
    return UPSTREAM


def test_upstream_pin_commit(upstream_tree: Path) -> None:
    assert _git("rev-parse", "HEAD") == PIN


def test_upstream_worktree_clean(upstream_tree: Path) -> None:
    assert _git("status", "--porcelain") == ""


def test_nandatown_version_when_importable(upstream_tree: Path) -> None:
    try:
        import nandatown
    except ImportError:
        pytest.skip("nandatown not installed in this environment")
    assert getattr(nandatown, "__version__", None) == "0.2.0"


def test_third_party_notices_still_contains_mit() -> None:
    text = NOTICES.read_text(encoding="utf-8")
    assert "MIT" in text