# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

pytest.importorskip("nandatown")

from demos.esl_process.driver import run_esl_process
from demos.esl_process.replay import comparable_trace_details


def _run_off(tmp: Path):
    return run_esl_process(
        out_dir=tmp,
        sharing="off",
        j=3,
        t_rounds=12,
        switch_round=9,
        market_seed=0,
        lease_seconds=3.0,
        cold_start_n=3,
        deadline_seconds=60.0,
    )


def test_same_seed_identical_buyer_trace():
    with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
        ra = _run_off(Path(a))
        rb = _run_off(Path(b))
        assert comparable_trace_details(ra["trace"]) == comparable_trace_details(rb["trace"])