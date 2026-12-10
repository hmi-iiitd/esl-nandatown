# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import html as html_lib
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from esl_deploy.config import SHARING_LABEL_OFF, SHARING_LABEL_UNTESTED

from demos.report.build_report import (
    CLAIMS_PATH,
    DEMO_SENTENCE,
    build_esl_native_report,
    build_esl_process_report,
    extract_panel,
    load_jsonl_gz,
    verify_manifest_file,
    _read_manifest,
)


def test_build_reports_from_committed_traces():
    with tempfile.TemporaryDirectory() as td:
        out = Path(td)
        d2 = build_esl_native_report(
            d2_dir=ROOT / "demos" / "esl_native" / "results",
            manifest_path=ROOT / "demos" / "esl_native" / "results" / "seed0_manifest_D4r1.sha256",
            out_path=out / "esl_native_seed0.html",
        )
        d3 = build_esl_process_report(
            d3_trace_dir=ROOT / "demos" / "esl_process" / "results",
            manifest_path=ROOT / "demos" / "esl_process" / "results" / "seed0_manifest_D4r2.sha256",
            out_path=out / "esl_process_seed0.html",
        )
        assert d2.is_file() and d2.stat().st_size > 5000
        assert d3.is_file() and d3.stat().st_size > 5000
        h2 = d2.read_text(encoding="utf-8")
        h3 = d3.read_text(encoding="utf-8")
        claims = CLAIMS_PATH.read_text(encoding="utf-8")
        escaped = html_lib.escape(claims)
        assert escaped in h2 and escaped in h3
        assert "Supported:" in h2 and "J=30, mode X (H1)" in h2
        assert html_lib.escape(DEMO_SENTENCE) in h2 and html_lib.escape(DEMO_SENTENCE) in h3
        assert SHARING_LABEL_OFF in h2 and SHARING_LABEL_OFF in h3
        assert SHARING_LABEL_UNTESTED in h2 and SHARING_LABEL_UNTESTED in h3
        assert "not ranked" in h2.lower() or "not ranked against" in h2.lower()
        assert "reputation.v1" in h2 or "reputation score" in h2.lower()
        assert "Town's public reputation score" not in h3
        assert "γ=0.9" in h2 and "δ=1e-4" in h2 and "λ=2" in h2
        assert "γ=0.9" in h3 and "δ=1e-4" in h3 and "λ=2" in h3
        assert "Accepted-learner view" in h2
        assert "illustrative, non-evaluated, not evidence" in h2
        assert "n/a — no reputation in D3 (E6)" in h3


def test_d2_delivery_rows_include_rating():
    off_path = ROOT / "demos" / "esl_native" / "results" / "seed0_off.jsonl.gz"
    off_ev = load_jsonl_gz(off_path)
    panel = extract_panel(
        off_ev,
        sharing="off",
        sharing_label=SHARING_LABEL_OFF,
        switch_round=60,
        include_reputation=True,
    )
    with_delivery = [r for r in panel.tx_rows if r.get("label")]
    assert with_delivery, "expected delivery rows with labels"
    missing = [r["round"] for r in with_delivery if r.get("rating") not in ("good", "bad")]
    assert not missing, f"rounds missing rating: {missing[:8]}"


def test_manifest_mismatch_raises():
    manifest = _read_manifest(ROOT / "demos" / "esl_native" / "results" / "seed0_manifest.sha256")
    with tempfile.TemporaryDirectory() as td:
        bad = Path(td) / "seed0_off.jsonl.gz"
        bad.write_bytes(b"not a trace")
        with pytest.raises(ValueError, match="mismatch"):
            verify_manifest_file(bad, manifest, "seed0_off.jsonl.gz")