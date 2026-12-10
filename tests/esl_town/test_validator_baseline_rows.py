# SPDX-License-Identifier: Apache-2.0
"""Native reputation and Stock memory-lock pass esl_market validator."""

import pytest

from experiments.M3.run_cell import run_m3_cell
from esl_town.town.validator import _replay_baseline_action_probs, esl_market_validator
from nandatown.records import TownEvent
from nandatown.sim.runner import load_plugin_files
from nandatown.sim.validators import Trace

PLUGIN = "scenarios/esl_market_plugins.py"


def _tamper_stages(spec, engine, events):
    parsed = [TownEvent.model_validate(e) if isinstance(e, dict) else e for e in events]
    trace = Trace(parsed, engine.run_id)
    return {s.name: s.status for s in esl_market_validator(spec, trace)}


@pytest.mark.parametrize(
    "mode,row",
    [
        ("X", "Native reputation"),
        ("C", "Native reputation"),
        ("C", "Stock memory-lock"),
    ],
)
def test_baseline_rows_validator_passes(mode, row):
    load_plugin_files([PLUGIN])
    rec = run_m3_cell(
        mode=mode,
        row=row,
        seed=3,
        j=10,
        t=100,
        interval_i=50,
        hazard_h=0.01,
        plugin=PLUGIN,
        plugins_loaded=True,
    )
    assert rec["verdict"] == "passed", rec.get("validator_stages")


def _run_baseline_cell(mode: str, row: str):
    load_plugin_files([PLUGIN])
    from experiments.M3.run_cell import build_spec
    from nandatown.sim.runner import build_engine

    spec = build_spec(
        mode=mode,
        row=row,
        seed=3,
        j=10,
        t=100,
        interval_i=50,
        hazard_h=0.01,
        rho=0.9,
        plugin=PLUGIN,
    )
    load_plugin_files(spec.plugin_files)
    engine = build_engine(spec)
    engine.run()
    return spec, engine


def test_tamper_native_action_probs_fails_replay():
    spec, engine = _run_baseline_cell("X", "Native reputation")
    events = [e.model_dump() for e in engine.events]
    for ev in events:
        if ev["kind"] == "esl_action_draw":
            ev["detail"]["action_probs"] = [0.0, 0.0, 1.0]
            break
    st = _tamper_stages(spec, engine, events)
    assert st["esl_replay_equations"] == "failed"


def test_tamper_stock_action_probs_fails_replay():
    spec, engine = _run_baseline_cell("C", "Stock memory-lock")
    events = [e.model_dump() for e in engine.events]
    for ev in events:
        if ev["kind"] == "esl_action_draw":
            ev["detail"]["action_probs"] = [1.0, 0.0, 0.0]
            break
    st = _tamper_stages(spec, engine, events)
    assert st["esl_replay_equations"] == "failed"


class _Act:
    def __init__(self, detail: dict, event_id: str = "ev"):
        self.detail = detail
        self.event_id = event_id


class _Out:
    def __init__(self, detail: dict):
        self.detail = detail


def test_stock_relocking_trace_fails_replay():
    """PRD: lock on first fulfil-good only; moving lock to a second seller must fail."""
    actions = {
        ("buyer-1", 1): _Act(
            {"mode": "C", "action_probs": [0.5, 0.5], "candidates": ["s1", "s2"]}
        ),
        ("buyer-1", 2): _Act(
            {"mode": "C", "action_probs": [0.0, 1.0], "candidates": ["s1", "s2"]}
        ),
    }
    outcomes = {
        ("buyer-1", 1): _Out({"W": 1, "signal": 0, "seller": "s1"}),
        ("buyer-1", 2): _Out({"W": 1, "signal": 0, "seller": "s2"}),
    }
    ok, _ = _replay_baseline_action_probs(
        buyer="buyer-1",
        row="Stock memory-lock",
        expected_rounds=[1, 2],
        action_by_buyer_round=actions,
        outcome_by_buyer_round=outcomes,
        matching_by_round={},
    )
    assert ok is False


def test_stock_first_lock_replay_ok():
    actions = {
        ("buyer-1", 1): _Act(
            {"mode": "C", "action_probs": [0.5, 0.5], "candidates": ["s1", "s2"]}
        ),
        ("buyer-1", 2): _Act(
            {"mode": "C", "action_probs": [1.0, 0.0], "candidates": ["s1", "s2"]}
        ),
    }
    outcomes = {
        ("buyer-1", 1): _Out({"W": 1, "signal": 0, "seller": "s1"}),
        ("buyer-1", 2): _Out({"W": 1, "signal": 0, "seller": "s2"}),
    }
    ok, _ = _replay_baseline_action_probs(
        buyer="buyer-1",
        row="Stock memory-lock",
        expected_rounds=[1, 2],
        action_by_buyer_round=actions,
        outcome_by_buyer_round=outcomes,
        matching_by_round={},
    )
    assert ok is True