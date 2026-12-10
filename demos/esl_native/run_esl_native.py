# SPDX-License-Identifier: Apache-2.0
"""Run esl_native twice (sharing off, then untested) same seed (B6); persist traces (C1)."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DEMO = Path(__file__).resolve().parent
RUNS = REPO / "runs" / "D2"
RESULTS = DEMO / "results"
HISTORICAL_MANIFEST_BASENAME = "seed{seed}_manifest.sha256"
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from nandatown.sim.runner import build_engine, load_plugin_files
from nandatown.sim.scenario import ScenarioSpec, load_scenario_file
from nandatown.sim.validators import evaluate_scenario

from demos.esl_native.artifact_guard import refuse_overwrite
from demos.esl_native.persist import build_summary, peak_rss_kb, write_jsonl_gz


def run_configuration(
    *,
    spec_path: Path,
    sharing: str,
    seed: int,
    switch_round: int = 60,
    persist: bool = True,
    runs_dir: Path | None = None,
    overwrite: bool = False,
    demonstration_label: str | None = None,
) -> tuple[dict, list]:
    load_plugin_files([str(DEMO / "plugins.py")])
    spec = load_scenario_file(str(spec_path))
    spec.seed = seed
    data = spec.model_dump()
    for ag in data["agents"]:
        if ag["role"] == "esl_native_coordinator":
            ag["config"] = dict(ag["config"])
            ag["config"]["switch_round"] = switch_round
        if ag["role"] == "esl_native_buyer":
            ag["config"] = dict(ag["config"])
            ag["config"]["sharing"] = sharing
            ag["config"]["market_seed"] = seed
    spec2 = ScenarioSpec.model_validate(data)
    t0 = time.perf_counter()
    engine = build_engine(spec2)
    engine.run()
    wall = time.perf_counter() - t0
    rss = peak_rss_kb()
    result = evaluate_scenario(spec2, engine.run_id, engine.events)
    raw = sum(
        len((json.dumps(ev.model_dump()) + "\n").encode())
        for ev in engine.events
    )
    out_dir = runs_dir or RUNS
    gzip_path = out_dir / f"seed{seed}_{sharing}.jsonl.gz"
    summary_path = out_dir / f"seed{seed}_{sharing}_summary.json"
    gzip_bytes = 0
    if persist:
        out_dir.mkdir(parents=True, exist_ok=True)
        refuse_overwrite(gzip_path, overwrite=overwrite)
        refuse_overwrite(summary_path, overwrite=overwrite)
        gzip_bytes = write_jsonl_gz(
            list(engine.events), gzip_path, demonstration_label=demonstration_label
        )
    summary = build_summary(
        seed=seed,
        sharing=sharing,
        wall_seconds=wall,
        peak_rss_kb=rss,
        events=list(engine.events),
        artifact_bytes=gzip_bytes or gzip_path.stat().st_size if gzip_path.is_file() else 0,
        raw_jsonl_bytes=raw,
        verdict=result.verdict,
        stages={s.name: s.status for s in result.stages},
        switch_round=switch_round,
    )
    if persist:
        summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        summary["artifact_gzip_path"] = str(gzip_path)
        summary["summary_path"] = str(summary_path)
    return summary, list(engine.events)


def historical_results_manifest(seed: int) -> Path:
    """Accepted D2 evidence manifest in git; must never be overwritten by runners."""
    return RESULTS / HISTORICAL_MANIFEST_BASENAME.format(seed=seed)


def write_runs_manifest(seed: int, *, runs_dir: Path | None = None) -> Path:
    out_dir = runs_dir or RUNS
    manifest = out_dir / HISTORICAL_MANIFEST_BASENAME.format(seed=seed)
    if manifest.resolve() == historical_results_manifest(seed).resolve():
        manifest = out_dir / f"seed{seed}_manifest_runs.sha256"
    lines = []
    for sharing in ("off", "untested"):
        p = out_dir / f"seed{seed}_{sharing}.jsonl.gz"
        if not p.is_file():
            raise FileNotFoundError(p)
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        lines.append(f"{h}  {p.name}")
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return manifest


ILLUSTRATIVE_HORIZON_LABEL = "illustrative, non-evaluated, not evidence"


def publish_committed_results(
    seed: int,
    *,
    runs_dir: Path | None = None,
    overwrite: bool = False,
    manifest_name: str | None = None,
    manifest_comment: str | None = None,
    t300: bool = False,
) -> Path:
    """Copy canonical runs/D2 gzips into demos/esl_native/results/ and refresh D4r1 manifest."""
    src_dir = runs_dir or RUNS
    RESULTS.mkdir(parents=True, exist_ok=True)
    for protected in (
        historical_results_manifest(seed),
        RESULTS / f"seed{seed}_manifest_D4.sha256",
    ):
        if protected.exists() and runs_dir and Path(runs_dir).resolve() == RESULTS.resolve():
            raise ValueError(f"refusing to treat results/ as --runs-dir (would risk {protected.name})")
    def dest_name(sharing: str) -> str:
        if t300:
            return f"seed{seed}_T300_{sharing}.jsonl.gz"
        return f"seed{seed}_{sharing}.jsonl.gz"

    for sharing in ("off", "untested"):
        name = dest_name(sharing)
        src = src_dir / f"seed{seed}_{sharing}.jsonl.gz"
        dest = RESULTS / name
        refuse_overwrite(dest, overwrite=overwrite)
        shutil.copy2(src, dest)
    if t300:
        default_manifest = f"seed{seed}_T300_manifest.sha256"
    else:
        default_manifest = f"seed{seed}_manifest_D4r1.sha256"
    manifest = RESULTS / (manifest_name or default_manifest)
    refuse_overwrite(manifest, overwrite=overwrite)
    comment = manifest_comment or "# Canonical deterministic D2 trace bytes (D4 correct r1). See notes/D4_correct_r1.md"
    lines = [comment]
    for sharing in ("off", "untested"):
        name = dest_name(sharing)
        p = RESULTS / name
        lines.append(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {name}")
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Run esl_native off + untested")
    parser.add_argument("seed", type=int, nargs="?", default=0)
    parser.add_argument("--spec", type=Path, default=DEMO / "esl_native.yaml", help="Scenario YAML")
    parser.add_argument("--overwrite", action="store_true", help="Allow overwriting existing runs/D2 files")
    parser.add_argument("--runs-dir", type=Path, default=RUNS, help="Output directory for traces")
    parser.add_argument(
        "--illustrative-horizon",
        action="store_true",
        help=f"Tag trace bytes with “{ILLUSTRATIVE_HORIZON_LABEL}”",
    )
    parser.add_argument(
        "--publish-results",
        action="store_true",
        help="Copy traces to demos/esl_native/results/ and update seed0_manifest_D4r1.sha256",
    )
    parser.add_argument(
        "--publish-t300",
        action="store_true",
        help="Copy illustrative T=300 traces to seed0_T300_*.jsonl.gz + seed0_T300_manifest.sha256",
    )
    args = parser.parse_args()
    demo_label = ILLUSTRATIVE_HORIZON_LABEL if args.illustrative_horizon else None
    out = []
    for sharing in ("off", "untested"):
        summary, _ev = run_configuration(
            spec_path=args.spec,
            sharing=sharing,
            seed=args.seed,
            runs_dir=args.runs_dir,
            overwrite=args.overwrite,
            demonstration_label=demo_label,
        )
        out.append(summary)
    manifest = write_runs_manifest(args.seed, runs_dir=args.runs_dir)
    committed = None
    if args.publish_results:
        committed = publish_committed_results(
            args.seed, runs_dir=args.runs_dir, overwrite=args.overwrite
        )
    if args.publish_t300:
        committed = publish_committed_results(
            args.seed,
            runs_dir=args.runs_dir,
            overwrite=args.overwrite,
            t300=True,
            manifest_comment=f"# {ILLUSTRATIVE_HORIZON_LABEL}. T=300 illustrative horizon (D4 addendum).",
        )
    print(
        json.dumps(
            {
                "runs": out,
                "manifest": str(manifest),
                "committed_manifest": str(committed) if committed else None,
            },
            indent=2,
        )
    )
    return 0 if all(r["verdict"] == "passed" for r in out) else 1


if __name__ == "__main__":
    raise SystemExit(main())