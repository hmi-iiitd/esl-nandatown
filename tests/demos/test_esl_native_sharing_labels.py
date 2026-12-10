# SPDX-License-Identifier: Apache-2.0
"""B6/C3: every esl_native_* record (all emitters) carries the sharing label."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / "demos" / "esl_native"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from esl_deploy.config import SHARING_LABEL_OFF, SHARING_LABEL_UNTESTED

from demos.esl_native.run_esl_native import run_configuration


def _native_events(sharing: str):
    _summary, events = run_configuration(
        spec_path=DEMO / "esl_native.yaml",
        sharing=sharing,
        seed=0,
        persist=False,
    )
    return [e for e in events if e.kind.startswith("esl_native_")]


def test_off_run_every_esl_native_record_has_off_label():
    evs = _native_events("off")
    assert evs
    emitters = {e.observer for e in evs}
    assert emitters == {"buyer-1"}
    for e in evs:
        assert SHARING_LABEL_OFF in str(e.detail)
        assert SHARING_LABEL_UNTESTED not in str(e.detail)


def test_untested_run_every_esl_native_record_has_untested_label():
    evs = _native_events("untested")
    assert evs
    for e in evs:
        assert SHARING_LABEL_UNTESTED in str(e.detail)


def test_switch_events_are_not_esl_native_kind():
    _summary, events = run_configuration(
        spec_path=DEMO / "esl_native.yaml",
        sharing="off",
        seed=0,
        persist=False,
    )
    assert any(e.kind == "typed_seller_switch" for e in events)
    assert not any(e.kind == "esl_native_type_switch" for e in events)