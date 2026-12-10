# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from demos.report.build_report import load_jsonl_gz
from demos.esl_process.replay import comparable_trace_details

FIXTURE = ROOT / "tests" / "fixtures" / "d3_pre_d4r2"
COMMITTED = ROOT / "demos" / "esl_process" / "results"

SELECTOR_KIND = "esl_native_selector_config"


def _without_selector_config(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r.get("kind") != SELECTOR_KIND]


def test_d4r2_trace_has_selector_config():
    path = COMMITTED / "trace_seed0_off.jsonl.gz"
    rows = load_jsonl_gz(path)
    kinds = [r.get("kind") for r in rows[:8]]
    assert SELECTOR_KIND in kinds


@pytest.mark.parametrize(
    "name",
    [
        "trace_seed0_off.jsonl.gz",
        "trace_seed0_untested.jsonl.gz",
        "trace_seed0_T300_off.jsonl.gz",
        "trace_seed0_T300_untested.jsonl.gz",
    ],
)
def test_d4r2_logical_parity_vs_pre_r2(name: str):
    old_path = FIXTURE / name
    new_path = COMMITTED / name
    assert old_path.is_file() and new_path.is_file()
    old = _without_selector_config(load_jsonl_gz(old_path))
    new = _without_selector_config(load_jsonl_gz(new_path))
    assert comparable_trace_details(old) == comparable_trace_details(new)