# SPDX-License-Identifier: Apache-2.0
"""Minimal example passes esl_market validator (dev seed 0)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nandatown.sim.runner import build_engine, load_plugin_files
from nandatown.sim.scenario import load_scenario_file
from nandatown.sim.validators import evaluate_scenario

SCENARIO = Path(__file__).resolve().parent / "scenario.yaml"


def test_minimal_example_passes():
    spec = load_scenario_file(str(SCENARIO))
    assert spec.seed == 0
    load_plugin_files(spec.plugin_files)
    engine = build_engine(spec)
    engine.run()
    result = evaluate_scenario(spec, engine.run_id, engine.events)
    assert result.verdict == "passed"
    esl_stages = [s for s in result.stages if s.name.startswith("esl_")]
    assert esl_stages
    assert all(s.status == "passed" for s in esl_stages)