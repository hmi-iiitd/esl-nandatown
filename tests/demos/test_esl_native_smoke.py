# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / "demos" / "esl_native"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nandatown.sim.runner import build_engine, load_plugin_files
from nandatown.sim.scenario import ScenarioSpec, load_scenario_file
from nandatown.sim.validators import evaluate_scenario

from esl_deploy.config import SHARING_LABEL_OFF, SHARING_LABEL_UNTESTED


def _run(sharing: str):
    load_plugin_files([str(DEMO / "plugins.py")])
    spec = load_scenario_file(str(DEMO / "esl_native_smoke.yaml"))
    data = spec.model_dump()
    for ag in data["agents"]:
        if ag["role"] == "esl_native_buyer":
            ag["config"]["sharing"] = sharing
    spec2 = ScenarioSpec.model_validate(data)
    engine = build_engine(spec2)
    engine.run()
    result = evaluate_scenario(spec2, engine.run_id, engine.events)
    return result, list(engine.events)


def test_smoke_off_and_untested_labels():
    r1, ev1_raw = _run("off")
    assert r1.verdict == "passed"
    r2, ev2_raw = _run("untested")
    assert r2.verdict == "passed"
    ev2 = [e for e in ev2_raw if e.kind.startswith("esl_native_") and e.observer == "buyer-1"]
    assert all(SHARING_LABEL_UNTESTED in str(e.detail) for e in ev2)
    ev1 = [e for e in ev1_raw if e.kind.startswith("esl_native_") and e.observer == "buyer-1"]
    assert all(SHARING_LABEL_OFF in str(e.detail) for e in ev1)
    assert not any(SHARING_LABEL_UNTESTED in str(e.detail) for e in ev1)