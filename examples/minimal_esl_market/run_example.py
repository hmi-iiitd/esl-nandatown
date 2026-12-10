# SPDX-License-Identifier: Apache-2.0
"""Run one minimal ESL market episode (dev seed 0 only)."""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nandatown.sim.runner import build_engine, load_plugin_files
from nandatown.sim.scenario import load_scenario_file
from nandatown.sim.validators import evaluate_scenario

SCENARIO = Path(__file__).resolve().parent / "scenario.yaml"


def main() -> None:
    spec = load_scenario_file(str(SCENARIO))
    load_plugin_files(spec.plugin_files)
    engine = build_engine(spec)
    engine.run()
    result = evaluate_scenario(spec, engine.run_id, engine.events)
    kinds = Counter(e.kind for e in engine.events if e.kind.startswith("esl_"))
    print(f"verdict={result.verdict}")
    print(f"events_total={len(engine.events)}")
    for kind in sorted(kinds):
        print(f"esl_events {kind}={kinds[kind]}")
    if result.verdict != "passed":
        for stage in result.stages:
            if stage.name.startswith("esl_") and stage.status != "passed":
                print(f"stage {stage.name}={stage.status}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()