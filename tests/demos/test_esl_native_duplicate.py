# SPDX-License-Identifier: Apache-2.0
"""B3: duplicate delivery fault → one observe, duplicate_ignored."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / "demos" / "esl_native"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nandatown.sim.runner import build_engine, load_plugin_files
from nandatown.sim.scenario import load_scenario_file


def test_duplicate_delivery_one_esl_observe():
    load_plugin_files([str(DEMO / "plugins.py")])
    spec = load_scenario_file(str(DEMO / "esl_native.yaml"))
    engine = build_engine(spec)
    engine.run()
    observes = [e for e in engine.events if e.kind == "esl_native_observe"]
    dup_markers = [
        e for e in observes if e.detail.get("marker") == "duplicate_ignored"
    ]
    assert len(dup_markers) >= 1
    order_ids = [e.detail.get("outcome_id") for e in observes if e.detail.get("observed")]
    assert len(order_ids) == len(set(order_ids))
    pays = [e for e in engine.events if e.kind == "payment_settled"]
    rates = [e for e in engine.events if e.kind == "reputation_updated"]
    assert len(rates) >= len(set(order_ids))
    assert not [e for e in engine.events if e.kind == "escrow_held"]