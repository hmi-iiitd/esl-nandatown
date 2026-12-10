# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import copy
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

pytest.importorskip("nandatown")

from demos.esl_process.driver import run_esl_process
from demos.esl_process.replay import replay_buyer_trace


def test_replay_corruption_fails():
    with tempfile.TemporaryDirectory() as td:
        res = run_esl_process(
            out_dir=Path(td),
            sharing="off",
            j=3,
            t_rounds=8,
            switch_round=9,
            market_seed=3,
            lease_seconds=3.0,
            cold_start_n=2,
            deadline_seconds=60.0,
        )
        trace = copy.deepcopy(res["trace"])
        for row in trace:
            if row["kind"] == "esl_native_belief_update":
                row["detail"]["signal"] = (int(row["detail"]["signal"]) + 1) % 3
                break
        ok, fails = replay_buyer_trace(trace, seed=3, sharing="off", cold_start_n=2)
        assert not ok
        assert fails