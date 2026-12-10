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
from demos.esl_process.replay import cross_check_deliveries


def test_crash_before_ack_single_belief_update():
    with tempfile.TemporaryDirectory() as td:
        res = run_esl_process(
            out_dir=Path(td),
            sharing="off",
            j=3,
            t_rounds=8,
            switch_round=9,
            market_seed=2,
            lease_seconds=2.0,
            cold_start_n=5,
            crash_after_persist_before_ack=1,
            deadline_seconds=90.0,
        )
        crashed_oid = "order-buyer-1-6"
        obs = [r for r in res["trace"] if r["kind"] == "esl_native_observe"]
        dup = [
            r
            for r in obs
            if r["detail"].get("marker") == "duplicate_ignored"
            and r["detail"].get("outcome_id") == crashed_oid
        ]
        beliefs = [
            r
            for r in res["trace"]
            if r["kind"] == "esl_native_belief_update"
            and r["detail"].get("outcome_id") == crashed_oid
        ]
        assert len(beliefs) == 1
        assert len(dup) == 1
        assert cross_check_deliveries(res["events"], res["trace"]) == []
        msg_n = len(
            [
                e
                for e in res["events"]
                if e.get("kind") == "message_accepted"
                and (e.get("detail") or {}).get("kind") == "esl_delivery"
                and (e.get("detail") or {}).get("to") == "buyer-1"
            ]
        )
        trace_n = len([r for r in res["trace"] if r["kind"] == "esl_native_belief_update"])
        assert msg_n == trace_n