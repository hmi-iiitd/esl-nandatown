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
pytest.importorskip("httpx")

from esl_deploy.config import SHARING_LABEL_OFF, SHARING_LABEL_UNTESTED
from demos.esl_process.driver import run_esl_process
from demos.esl_process.replay import cross_check_deliveries, replay_buyer_trace


def _smoke_cfg(tmp: Path, sharing: str):
    return run_esl_process(
        out_dir=tmp,
        sharing=sharing,
        j=3,
        t_rounds=12,
        switch_round=9,
        market_seed=0,
        lease_seconds=3.0,
        cold_start_n=3,
        deadline_seconds=60.0,
    )


def test_smoke_off_and_untested():
    for sharing in ("off", "untested"):
        with tempfile.TemporaryDirectory() as td:
            res = _smoke_cfg(Path(td), sharing)
            ok, fails = replay_buyer_trace(
                res["trace"], seed=0, sharing=sharing, cold_start_n=3
            )
            assert ok, fails
            assert cross_check_deliveries(res["events"], res["trace"]) == []
            label = SHARING_LABEL_UNTESTED if sharing == "untested" else SHARING_LABEL_OFF
            esl = [r for r in res["trace"] if r["kind"].startswith("esl_native_")]
            assert esl
            assert all(r["detail"].get("sharing_label") == label for r in esl)
            switches = [r for r in res["trace"] if r["kind"] == "typed_seller_switch"]
            assert len(switches) >= 1
            assert all("sharing_label" not in r["detail"] for r in switches)
            assert (
                "0100007F" in res["loopback_report"]
                or "127.0.0.1" in res["loopback_report"]
                or "listeners=none" in res["loopback_report"]
            )