# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import copy
import json
import os
import time
from pathlib import Path

import pytest

from esl_town.core import bayes_step, replay_prototype_flush
from esl_town.town.validator import esl_market_validator
from nandatown.records import TownEvent
from nandatown.sim.runner import build_engine, load_plugin_files, run_lab
from nandatown.sim.scenario import AgentSpec, ScenarioSpec, load_scenario_file
from nandatown.sim.validators import Trace, evaluate_scenario

REPO = Path(__file__).resolve().parents[2]
SMOKE = REPO / "scenarios" / "esl_market_smoke.yaml"
SMOKE_C = REPO / "scenarios" / "esl_market_smoke_C.yaml"
LEARNER_ROWS = ("ESL", "No-Sharing-clean", "Fixed-K")


def _run_scenario(
    path: Path,
    *,
    learner: str = "ESL",
    seed: int = 42,
    t: int | None = None,
    mode: str | None = None,
):
    spec = load_scenario_file(str(path))
    load_plugin_files(spec.plugin_files)
    if learner != "ESL" or seed != 42 or t is not None or mode is not None:
        agents = []
        for a in spec.agents:
            cfg = dict(a.config)
            if a.role == "esl_buyer":
                cfg["learner"] = learner
                if mode is not None:
                    cfg["mode"] = mode
            if t is not None and a.role == "esl_market":
                cfg["T"] = t
            if mode is not None and a.role == "esl_market":
                cfg["mode"] = mode
            agents.append(AgentSpec(name=a.name, role=a.role, config=cfg))
        spec = ScenarioSpec.model_validate(
            {**spec.model_dump(), "seed": seed, "agents": agents}
        )
    engine = build_engine(spec)
    engine.run()
    return spec, engine


def _esl_stages(spec, engine, events=None):
    evs = engine.events if events is None else events
    return {
        s.name: s.status
        for s in evaluate_scenario(spec, engine.run_id, evs).stages
        if s.name.startswith("esl_")
    }


def _assert_esl_pass(spec, engine):
    stages = _esl_stages(spec, engine)
    for name, status in stages.items():
        assert status == "passed", f"{name}={status}"


def test_smoke_engine_and_validator():
    spec, engine = _run_scenario(SMOKE)
    _assert_esl_pass(spec, engine)
    assert evaluate_scenario(spec, engine.run_id, engine.events).verdict == "passed"


@pytest.mark.parametrize("learner", LEARNER_ROWS)
@pytest.mark.parametrize("path", [SMOKE, SMOKE_C])
def test_all_learner_rows_smoke(path, learner):
    spec, engine = _run_scenario(path, learner=learner)
    _assert_esl_pass(spec, engine)


def test_mode_c_offers_three_candidates_not_j():
    spec, engine = _run_scenario(SMOKE_C)
    m = next(e for e in engine.events if e.kind == "esl_matching")
    assert m.detail.get("n_candidates") == 3
    for assignment in m.detail["assignments"].values():
        assert len(assignment["candidates"]) == 3


def test_run_lab_cli_smoke(tmp_path):
    bundle, result = run_lab(str(SMOKE), str(tmp_path), seed=7)
    assert result.verdict == "passed"


def test_determinism_same_seed():
    _, e1 = _run_scenario(SMOKE, seed=99)
    _, e2 = _run_scenario(SMOKE, seed=99)
    sig = lambda e: [
        (x.kind, x.detail)
        for x in e.events
        if x.kind in ("esl_action_draw", "esl_signal_emitted", "esl_prototype_flush")
    ]
    assert sig(e1) == sig(e2)


def test_common_random_numbers_esl_vs_fixed_k():
    _, e_esl = _run_scenario(SMOKE, learner="ESL", seed=123)
    _, e_fix = _run_scenario(SMOKE, learner="Fixed-K", seed=123)

    def pack(e):
        m = [x.detail for x in e.events if x.kind == "esl_matching"]
        s = [x.detail for x in e.events if x.kind == "esl_seller_switch"]
        sig = [x.detail for x in e.events if x.kind == "esl_signal_emitted"]
        return m, s, sig

    assert pack(e_esl) == pack(e_fix)


def test_privacy_beliefs_not_in_shared_memory():
    _, engine = _run_scenario(SMOKE)
    mem = engine.layers["memory"]
    for agent in engine.agents.values():
        if agent.role != "esl_buyer":
            continue
        for other in engine.agents.values():
            if other.role != "esl_buyer" or other.name == agent.name:
                continue
            assert mem.recall(agent.name, f"belief_{other.name}") is None


def test_roles_loaded_only_via_plugins():
    spec = load_scenario_file(str(SMOKE))
    load_plugin_files(spec.plugin_files)
    from nandatown.sim.agents import ROLES as R

    assert "esl_buyer" in R
    assert all(a.role == "esl_buyer" for a in spec.agents if a.name.startswith("buyer"))


def _tamper_stages(spec, engine, events):
    parsed = [TownEvent.model_validate(e) if isinstance(e, dict) else e for e in events]
    trace = Trace(parsed, engine.run_id)
    return {s.name: s.status for s in esl_market_validator(spec, trace)}


def test_validator_fails_posterior_tamper():
    spec, engine = _run_scenario(SMOKE)
    events = [e.model_dump() for e in engine.events]
    for ev in events:
        if ev["kind"] == "esl_belief_update":
            ev["detail"]["posterior"] = [0.0, 0.0, 1.0]
            break
    st = _tamper_stages(spec, engine, events)
    assert st["esl_replay_equations"] == "failed"


def test_validator_fails_p1_stale_belief_chain():
    spec, engine = _run_scenario(SMOKE)
    ev = list(engine.events)
    bel_idx = [i for i, x in enumerate(ev) if x.kind == "esl_belief_update"]
    fl_idx = [i for i, x in enumerate(ev) if x.kind == "esl_prototype_flush"]
    i = bel_idx[len(bel_idx) // 2]
    d = dict(ev[i].detail)
    buyer = d["buyer"]
    prev = [j for j in fl_idx if j < i and ev[j].observer == buyer]
    theta = (
        ev[prev[-1]].detail["theta_after"]
        if prev
        else next(x for x in ev if x.kind == "esl_theta_init" and x.observer == buyer).detail["theta"]
    )
    d["b_snap"] = [1 / 3, 1 / 3, 1 / 3]
    d["posterior"] = bayes_step(d["b_snap"], theta, int(d["signal"]), delta=1e-4)
    ev[i] = ev[i].model_copy(update={"detail": d})
    st = _tamper_stages(spec, engine, ev)
    assert st["esl_chain_integrity"] == "failed"


def test_validator_fails_p2_dropped_belief():
    spec, engine = _run_scenario(SMOKE)
    ev = list(engine.events)
    bel_idx = [i for i, x in enumerate(ev) if x.kind == "esl_belief_update"]
    ev2 = [x for k, x in enumerate(ev) if k != bel_idx[len(bel_idx) // 2]]
    st = _tamper_stages(spec, engine, ev2)
    assert st["esl_chain_integrity"] == "failed"


def test_validator_fails_p3_theta_before_jump():
    spec, engine = _run_scenario(SMOKE)
    ev = list(engine.events)
    fl_idx = [i for i, x in enumerate(ev) if x.kind == "esl_prototype_flush"]
    i = fl_idx[min(1, len(fl_idx) - 1)]
    d = dict(ev[i].detail)
    before = [[v + 0.5 for v in row] for row in d["theta_before"]]
    buf = [(r[0], int(r[1]), list(r[2])) for r in d["buffer"]]
    d["theta_before"] = before
    d["theta_after"] = replay_prototype_flush(
        before, buf, gamma=float(d["gamma"]), eta=float(d["eta"]), a=3
    )
    ev[i] = ev[i].model_copy(update={"detail": d})
    st = _tamper_stages(spec, engine, ev)
    assert st["esl_chain_integrity"] == "failed"


def test_empty_trace_not_passed():
    spec = load_scenario_file(str(SMOKE))
    stages = esl_market_validator(spec, Trace([], "empty"))
    assert stages[0].status == "not_enough_evidence"


def test_v1_vanished_buyer_fails_validator():
    spec, engine = _run_scenario(SMOKE)
    victim = "buyer-4"
    ev = [
        x
        for x in engine.events
        if not (
            x.observer == victim
            or (isinstance(x.detail, dict) and x.detail.get("buyer") == victim)
        )
    ]
    st = _tamper_stages(spec, engine, ev)
    assert st["esl_buyer_theta_init"] == "failed"
    assert st["esl_action_round_coverage"] == "failed"


def test_v5_truncated_rounds_fails_validator():
    spec, engine = _run_scenario(SMOKE, t=15)
    horizon = 15
    ev = [
        x
        for x in engine.events
        if not (
            isinstance(x.detail, dict)
            and isinstance(x.detail.get("round"), int)
            and x.detail["round"] > horizon - 5
        )
    ]
    st = _tamper_stages(spec, engine, ev)
    assert st["esl_round_schedule"] == "failed"
    assert st["esl_action_round_coverage"] == "failed"


@pytest.mark.slow
def test_timing_j30_t500_three_rows():
    buyers = [f"buyer-{i}" for i in range(1, 5)]
    sellers = [f"seller-{i}" for i in range(1, 31)]
    timings = {}
    for mode, n_cand in (("X", 3), ("C", 3)):
        for learner in LEARNER_ROWS:
            agents = [
                AgentSpec(
                    name="market",
                    role="esl_market",
                    config={
                        "market_seed": 42,
                        "T": 500,
                        "switch_interval": 50,
                        "switch_hazard": 0.01,
                        "mode": mode,
                        "n_candidates": n_cand,
                        "buyers": buyers,
                        "sellers": sellers,
                    },
                )
            ]
            for i, s in enumerate(sellers, 1):
                agents.append(
                    AgentSpec(
                        name=s,
                        role="esl_seller",
                        config={"market_seed": 42, "seller_index": i},
                    )
                )
            for b in buyers:
                agents.append(
                    AgentSpec(
                        name=b,
                        role="esl_buyer",
                        config={
                            "market_seed": 42,
                            "mode": mode,
                            "learner": learner,
                            "lambda": 2,
                            "K": 3,
                            "A": 3,
                            "M": 2,
                            "gamma": 0.9,
                            "eta": 0,
                        },
                    )
                )
            spec = ScenarioSpec(
                name="esl_timing",
                seed=42,
                validator="esl_market",
                plugin_files=[str(REPO / "scenarios" / "esl_market_plugins.py")],
                max_time=120_000,
                agents=agents,
            )
            load_plugin_files(spec.plugin_files)
            t0 = time.perf_counter()
            engine = build_engine(spec)
            engine.run()
            wall = time.perf_counter() - t0
            _assert_esl_pass(spec, engine)
            timings[f"{mode}_{learner}"] = wall
    assert max(timings.values()) < 600