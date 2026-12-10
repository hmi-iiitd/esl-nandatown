# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from demos.esl_native.artifact_guard import ArtifactExistsError
import hashlib

from demos.esl_native import run_esl_native as run_mod
from demos.esl_native.run_esl_native import run_configuration, write_runs_manifest

DEMO = ROOT / "demos" / "esl_native"
SPEC = DEMO / "esl_native.yaml"
SPEC_SMOKE = DEMO / "esl_native_smoke.yaml"


def test_canonical_trace_bytes_stable_across_reruns(tmp_path):
    kwargs = dict(spec_path=SPEC, seed=0, switch_round=60, runs_dir=tmp_path, overwrite=True)
    _, events1 = run_configuration(sharing="off", persist=True, **kwargs)
    path = tmp_path / "seed0_off.jsonl.gz"
    h1 = hashlib.sha256(path.read_bytes()).hexdigest()
    run_configuration(sharing="off", persist=True, **kwargs)
    h2 = hashlib.sha256(path.read_bytes()).hexdigest()
    assert h1 == h2
    assert len(events1) > 100


def test_write_runs_manifest_never_overwrites_historical_accepted_manifest(monkeypatch, tmp_path):
    monkeypatch.setattr(run_mod, "RESULTS", tmp_path)
    historical = tmp_path / "seed0_manifest.sha256"
    historical.write_text(
        "e8a5c98a92b8b8501c66c7c84da8ca3de33340959d02a2a6f503fb6c576fe937  seed0_off.jsonl.gz\n",
        encoding="utf-8",
    )
    for sharing in ("off", "untested"):
        (tmp_path / f"seed0_{sharing}.jsonl.gz").write_bytes(b"trace-bytes")
    manifest_path = write_runs_manifest(0, runs_dir=tmp_path)
    assert manifest_path.name == "seed0_manifest_runs.sha256"
    before = historical.read_bytes()
    assert b"e8a5c98a" in before
    write_runs_manifest(0, runs_dir=tmp_path)
    assert historical.read_bytes() == before


def test_run_configuration_refuses_overwrite_without_flag():
    with tempfile.TemporaryDirectory() as td:
        runs = Path(td)
        kwargs = dict(spec_path=SPEC_SMOKE, seed=0, switch_round=9, runs_dir=runs, overwrite=False)
        run_configuration(sharing="off", **kwargs)
        with pytest.raises(ArtifactExistsError):
            run_configuration(sharing="off", **kwargs)


def test_run_evidence_refuses_overwrite_without_flag(monkeypatch, tmp_path):
    pytest.importorskip("nandatown")
    import demos.esl_process.run_evidence as rev

    monkeypatch.setattr(rev, "RESULTS", tmp_path)
    monkeypatch.setattr(rev, "RUNS_D3", tmp_path / "d3")
    (tmp_path / "seed0_manifest.sha256").write_text("placeholder\n", encoding="utf-8")
    with pytest.raises(ArtifactExistsError):
        rev.publish(
            seed=0,
            j=3,
            t_rounds=4,
            switch_round=9,
            lease_seconds=3.0,
            cold_start_n=2,
            overwrite=False,
        )