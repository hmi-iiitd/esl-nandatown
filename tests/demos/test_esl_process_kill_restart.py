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


def _beliefs_tail(trace: list) -> list[tuple[str, list]]:
    out = []
    for row in trace:
        if row["kind"] != "esl_native_belief_update":
            continue
        d = row["detail"]
        out.append((str(d["seller"]), list(d["posterior"])))
    return out


def test_kill_restart_matches_no_kill_beliefs():
    kwargs = dict(
        sharing="off",
        j=3,
        t_rounds=12,
        switch_round=9,
        market_seed=1,
        lease_seconds=3.0,
        cold_start_n=3,
        deadline_seconds=90.0,
    )
    with tempfile.TemporaryDirectory() as ref, tempfile.TemporaryDirectory() as killed:
        base = run_esl_process(out_dir=Path(ref), **kwargs)
        stab = run_esl_process(out_dir=Path(killed), kill_round=6, **kwargs)
        assert _beliefs_tail(base["trace"]) == _beliefs_tail(stab["trace"])