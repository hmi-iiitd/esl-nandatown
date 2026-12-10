# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from demos.report.build_report import load_jsonl_gz
from demos.report.recovery_windows import window_table

ILLUSTRATIVE = "illustrative, non-evaluated, not evidence"


def test_t300_records_carry_illustrative_label():
    path = ROOT / "demos" / "esl_native" / "results" / "seed0_T300_off.jsonl.gz"
    if not path.is_file():
        pytest.skip("T300 artifacts not committed yet")
    rows = load_jsonl_gz(path)
    assert rows, "expected T300 trace rows"
    assert all(r.get("demonstration_label") == ILLUSTRATIVE for r in rows)


def test_window_table_has_post_switch_oracle_column():
    path = ROOT / "demos" / "esl_native" / "results" / "seed0_off.jsonl.gz"
    ev = load_jsonl_gz(path)
    wins = window_table(ev, seller="seller-3", t_max=120, switch_round=60)
    post = [w for w in wins if w["mean_oracle_pick_prob"] is not None]
    assert post, "expected oracle reference windows after switch"


def test_straddling_window_has_no_post_switch_reference():
    path = ROOT / "demos" / "esl_native" / "results" / "seed0_off.jsonl.gz"
    ev = load_jsonl_gz(path)
    wins = window_table(ev, seller="seller-1", t_max=120, switch_round=60)
    pre = next(w for w in wins if w["rounds"] == "41–59")
    assert pre["mean_oracle_pick_prob"] is None
    post = next(w for w in wins if w["rounds"].startswith("60"))
    assert post["mean_oracle_pick_prob"] is not None