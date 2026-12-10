# SPDX-License-Identifier: Apache-2.0
"""C2 (iv): same seed → identical esl_native_* details."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / "demos" / "esl_native"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from demos.esl_native.run_esl_native import run_configuration


def _native_detail_stream(sharing: str):
    _s, events = run_configuration(
        spec_path=DEMO / "esl_native.yaml",
        sharing=sharing,
        seed=0,
        persist=False,
    )
    rows = []
    for ev in events:
        if not ev.kind.startswith("esl_native_"):
            continue
        rows.append((ev.kind, ev.observer, ev.detail))
    return rows


def test_same_seed_off_run_identical_esl_native_details():
    a = _native_detail_stream("off")
    b = _native_detail_stream("off")
    assert a == b
    assert len(a) > 0


def test_switch_world_events_identical_across_sharing_configs():
    _, ev_off = run_configuration(
        spec_path=DEMO / "esl_native.yaml", sharing="off", seed=0, persist=False
    )
    _, ev_un = run_configuration(
        spec_path=DEMO / "esl_native.yaml", sharing="untested", seed=0, persist=False
    )
    sw_off = [e.detail for e in ev_off if e.kind == "typed_seller_switch"]
    sw_un = [e.detail for e in ev_un if e.kind == "typed_seller_switch"]
    assert sw_off == sw_un