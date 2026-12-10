# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from demos.esl_process.run_evidence import resolve_scratch_path


def test_live_parent_accepts_runs_tmp():
    p = resolve_scratch_path(ROOT / "runs" / "tmp" / "pytest-live", label="--live-dir", live_parent=True)
    assert "runs/tmp" in str(p)


def test_live_parent_refuses_committed_results():
    with pytest.raises(ValueError, match="must not be"):
        resolve_scratch_path(ROOT / "demos" / "esl_process" / "results", label="--live-dir", live_parent=True)


def test_live_parent_refuses_runs_d3():
    with pytest.raises(ValueError, match="must not be"):
        resolve_scratch_path(ROOT / "runs" / "D3", label="--live-dir", live_parent=True)