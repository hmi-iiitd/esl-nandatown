# SPDX-License-Identifier: Apache-2.0
"""B10 tamper tests must fail esl_decision_replay."""

import copy

from experiments.M3.run_cell import build_spec
from esl_town.town.validator import esl_market_validator
from nandatown.records import TownEvent
from nandatown.sim.runner import build_engine, load_plugin_files
from nandatown.sim.validators import Trace

PLUGIN = "scenarios/esl_market_plugins.py"


def _stages(spec, engine, events):
    parsed = [TownEvent.model_validate(e) if isinstance(e, dict) else e for e in events]
    return {s.name: s.status for s in esl_market_validator(spec, Trace(parsed, engine.run_id))}


def _run(mode, row, **kw):
    load_plugin_files([PLUGIN])
    spec = build_spec(
        mode=mode,
        row=row,
        seed=3,
        j=10,
        t=200,
        interval_i=50,
        hazard_h=0.0,
        rho=kw.get("rho", 0.9),
        plugin=PLUGIN,
    )
    engine = build_engine(spec)
    engine.run()
    return spec, engine


def test_clean_passes_decision_replay():
    spec, engine = _run("X", "ESL")
    st = _stages(spec, engine, [e.model_dump() for e in engine.events])
    assert st["esl_decision_replay"] == "passed"


def test_tamper_native_draw_fails_decision():
    spec, engine = _run("X", "Native reputation")
    evs = [e.model_dump() for e in engine.events]
    for ev in evs:
        if ev["kind"] == "esl_action_draw" and int(ev["detail"].get("action", -1)) == 0:
            ev["detail"]["action"] = 1
            break
    assert _stages(spec, engine, evs)["esl_decision_replay"] == "failed"


def test_tamper_esl_pred_fails_decision():
    spec, engine = _run("X", "ESL")
    evs = [e.model_dump() for e in engine.events]
    for ev in evs:
        if ev["kind"] == "esl_action_draw" and ev["detail"].get("pred"):
            ev["detail"]["pred"] = [0.34, 0.33, 0.33]
            break
    assert _stages(spec, engine, evs)["esl_decision_replay"] == "failed"


def test_tamper_stock_pick_uniform_fails():
    spec, engine = _run("C", "Stock memory-lock")
    evs = [e.model_dump() for e in engine.events]
    for ev in evs:
        if ev["kind"] == "esl_action_draw":
            d = ev["detail"]
            if len(d.get("action_probs", [])) >= 2 and d["action_probs"][0] == d["action_probs"][1]:
                d["picked_index"] = 1 - int(d["picked_index"])
                break
    assert _stages(spec, engine, evs)["esl_decision_replay"] == "failed"