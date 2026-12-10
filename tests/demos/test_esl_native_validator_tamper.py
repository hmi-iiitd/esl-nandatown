# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / "demos" / "esl_native"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nandatown.sim.runner import build_engine, load_plugin_files
from nandatown.sim.scenario import load_scenario_file
from nandatown.sim.validators import Trace, evaluate_scenario

from demos.esl_native.plugins import esl_native_validator


@pytest.fixture(scope="module")
def clean_events():
    load_plugin_files([str(DEMO / "plugins.py")])
    spec = load_scenario_file(str(DEMO / "esl_native_smoke.yaml"))
    engine = build_engine(spec)
    engine.run()
    return spec, list(engine.events)


def test_corrupt_theta_fails_replay(clean_events):
    spec, events = clean_events
    evs = copy.deepcopy(events)
    for ev in evs:
        if ev.kind == "esl_native_theta_init":
            ev.detail["theta"][0][0] += 0.01
            break
    stages = esl_native_validator(spec, Trace(evs))
    st = next(s for s in stages if s.name == "esl_native_d1_replay")
    assert st.status == "failed"


def test_corrupt_pick_fails_replay(clean_events):
    spec, events = clean_events
    evs = copy.deepcopy(events)
    for ev in evs:
        if ev.kind == "esl_native_partner_choice" and ev.detail.get("draw") == "logit":
            ev.detail["picked_index"] = int(ev.detail["picked_index"]) ^ 1
            break
    stages = esl_native_validator(spec, Trace(evs))
    st = next(s for s in stages if s.name == "esl_native_d1_replay")
    assert st.status == "failed"