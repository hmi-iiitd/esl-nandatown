# SPDX-License-Identifier: Apache-2.0
"""Publish D3 evidence artifacts under demos/esl_process/results/ (tracked)."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

from esl_deploy.config import SHARING_LABEL_OFF, SHARING_LABEL_UNTESTED
from esl_deploy.replay import ReplayStats

from demos.esl_native.artifact_guard import refuse_any_exist, refuse_overwrite
from demos.esl_process.driver import run_esl_process
from demos.esl_process.persist import write_trace_jsonl_gz
from demos.esl_process.replay import cross_check_deliveries, replay_buyer_trace
from demos.esl_process.security import assert_admin_token_absent_from_files
from demos.esl_process.summary import pick_analytics_from_trace

ILLUSTRATIVE_HORIZON_LABEL = "illustrative, non-evaluated, not evidence"

RESULTS = Path(__file__).resolve().parent / "results"
ROOT = Path(__file__).resolve().parents[2]
RUNS_D3 = ROOT / "runs" / "D3"
RUNS_TMP = ROOT / "runs" / "tmp"
LIVE_DIR_DEFAULT = RUNS_TMP / "esl-process-live"

_FORBIDDEN_OUTPUT_DIRS = (
    ROOT / "demos" / "esl_native" / "results",
    ROOT / "demos" / "esl_process" / "results",
    ROOT / "runs" / "D2",
    ROOT / "runs" / "D3",
)


def resolve_scratch_path(path: Path, *, label: str, live_parent: bool = False) -> Path:
    resolved = path.resolve()
    for bad in _FORBIDDEN_OUTPUT_DIRS:
        if resolved == bad.resolve():
            raise ValueError(f"refusing {label} {path}: must not be {bad}")
    if live_parent:
        try:
            resolved.relative_to(RUNS_TMP.resolve())
        except ValueError as exc:
            raise ValueError(f"{label} must resolve under {RUNS_TMP}") from exc
    return resolved


def _sharing_label(sharing: str) -> str:
    return SHARING_LABEL_UNTESTED if sharing == "untested" else SHARING_LABEL_OFF


def _validate_esl_native_labels(trace: list[dict[str, Any]], sharing: str) -> None:
    want = _sharing_label(sharing)
    for row in trace:
        if not str(row.get("kind", "")).startswith("esl_native_"):
            continue
        if row["detail"].get("sharing_label") != want:
            raise ValueError(f"label mismatch on {row.get('kind')}")


def _digest_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _output_paths(
    seed: int,
    *,
    results_dir: Path,
    runs_d3_dir: Path,
    trace_tag: str = "",
    traces_only: bool = False,
    manifest_name: str | None = None,
) -> list[Path]:
    paths = [
        results_dir / (manifest_name or f"seed{seed}_manifest.sha256"),
    ]
    if not traces_only:
        paths.append(results_dir / f"seed{seed}_summary.json")
    for sharing in ("off", "untested"):
        if not traces_only:
            paths.append(results_dir / f"events_seed{seed}_{sharing}.json.gz")
        tn = f"trace_seed{seed}{trace_tag}_{sharing}.jsonl.gz"
        paths.append(results_dir / tn)
        paths.append(runs_d3_dir / tn)
    return paths


def publish(
    *,
    seed: int = 0,
    j: int = 4,
    t_rounds: int = 120,
    switch_round: int = 60,
    lease_seconds: float = 5.0,
    cold_start_n: int = 5,
    overwrite: bool = False,
    results_dir: Path | None = None,
    runs_d3_dir: Path | None = None,
    trace_tag: str = "",
    demonstration_label: str | None = None,
    manifest_name: str | None = None,
    traces_only: bool = False,
    live_dir: Path | None = None,
) -> dict:
    results = resolve_scratch_path(results_dir or RESULTS, label="--results-dir")
    runs_d3 = resolve_scratch_path(runs_d3_dir or RUNS_D3, label="--runs-d3-dir")
    live_parent = resolve_scratch_path(live_dir or LIVE_DIR_DEFAULT, label="--live-dir", live_parent=True)
    live_parent.mkdir(parents=True, exist_ok=True)
    results.mkdir(parents=True, exist_ok=True)
    runs_d3.mkdir(parents=True, exist_ok=True)
    refuse_any_exist(
        _output_paths(
            seed,
            results_dir=results,
            runs_d3_dir=runs_d3,
            trace_tag=trace_tag,
            traces_only=traces_only,
            manifest_name=manifest_name,
        ),
        overwrite=overwrite,
    )
    manifest_lines: list[str] = []
    peak_rss = 0
    wall_total = 0.0
    loopback_report = ""
    pick_off: dict = {}
    pick_untested: dict = {}
    replay_reports: list[dict[str, Any]] = []
    summaries = []

    for sharing in ("off", "untested"):
        with tempfile.TemporaryDirectory(dir=live_parent) as td:
            res = run_esl_process(
                out_dir=Path(td),
                sharing=sharing,
                j=j,
                t_rounds=t_rounds,
                switch_round=switch_round,
                market_seed=seed,
                lease_seconds=lease_seconds,
                cold_start_n=cold_start_n,
                deadline_seconds=max(300.0, t_rounds * 2.5),
            )
            peak_rss = max(peak_rss, int(res["peak_rss_bytes"]))
            wall_total += float(res["wall_seconds"])
            if sharing == "off":
                loopback_report = str(res["loopback_report"])
            picks = pick_analytics_from_trace(res["trace"], switch_round=switch_round)
            if sharing == "off":
                pick_off = picks
            else:
                pick_untested = picks

            _validate_esl_native_labels(res["trace"], sharing)
            cross_fail = cross_check_deliveries(res["events"], res["trace"])
            if cross_fail:
                raise RuntimeError(f"cross_check failed {sharing}: {cross_fail}")

            stats = ReplayStats()
            ok, fails = replay_buyer_trace(
                res["trace"],
                seed=seed,
                sharing=sharing,
                cold_start_n=cold_start_n,
                stats=stats,
            )
            if not ok:
                raise RuntimeError(f"replay failed {sharing}: {fails[:6]}")
            replay_reports.append(
                {
                    "sharing": sharing,
                    "replay_ok": ok,
                    "draws_compared": stats.draws_compared,
                    "beliefs_compared": stats.beliefs_compared,
                    "flushes_compared": stats.flushes_compared,
                    "max_posterior_diff": stats.max_posterior_diff,
                    "max_theta_diff": stats.max_theta_diff,
                    "max_action_probs_diff": stats.max_action_probs_diff,
                    "cross_check_failures": cross_fail,
                }
            )

            if not traces_only:
                events_name = f"events_seed{seed}_{sharing}.json.gz"
                shutil.copy2(Path(res["events_path"]), results / events_name)
                manifest_lines.append(f"{_digest_file(results / events_name)}  {events_name}")

            trace_name = f"trace_seed{seed}{trace_tag}_{sharing}.jsonl.gz"
            trace_gz_results = results / trace_name
            trace_gz_runs = runs_d3 / trace_name
            write_trace_jsonl_gz(
                res["trace"], trace_gz_results, demonstration_label=demonstration_label
            )
            if trace_gz_results.resolve() != trace_gz_runs.resolve():
                shutil.copy2(trace_gz_results, trace_gz_runs)
            manifest_lines.append(f"{_digest_file(trace_gz_results)}  {trace_name}")

            summ = {
                    "sharing": sharing,
                    "run_id": res["run_id"],
                    "wall_seconds": res["wall_seconds"],
                    "peak_rss_bytes": res["peak_rss_bytes"],
                    "trace_file": trace_name,
                    "trace_events": len(res["trace"]),
                    "delivery_msg_count": len(
                        [e for e in res["events"] if e.get("kind") == "message_accepted"
                         and (e.get("detail") or {}).get("kind") == "esl_delivery"
                         and (e.get("detail") or {}).get("to") == "buyer-1"]
                    ),
                    "belief_update_count": len(
                        [r for r in res["trace"] if r["kind"] == "esl_native_belief_update"]
                    ),
                }
            if not traces_only:
                summ["events_file"] = events_name
            summaries.append(summ)

    manifest_path = results / (manifest_name or f"seed{seed}_manifest.sha256")
    header: list[str] = []
    if demonstration_label:
        header.append(f"# {demonstration_label}")
    manifest_path.write_text("\n".join(header + manifest_lines) + "\n", encoding="utf-8")
    written = [p for p in results.rglob("*") if p.is_file()]
    token_scan = assert_admin_token_absent_from_files(written, "")

    summary = {
        "seed": seed,
        "j": j,
        "t_rounds": t_rounds,
        "switch_round": switch_round,
        "lease_seconds": lease_seconds,
        "cold_start_n": cold_start_n,
        "wall_seconds_total": wall_total,
        "peak_rss_bytes_whole_tree": peak_rss,
        "peak_rss_mib": round(peak_rss / (1024 * 1024), 2),
        "loopback_report": loopback_report,
        "runs": summaries,
        "replay": replay_reports,
        "picks_off": pick_off,
        "picks_untested": pick_untested,
        "admin_token_in_results_files": token_scan,
        "switch_tracing_note": (
            "Buyer traces typed_seller_switch world events only; PartnerSelector "
            "is not informed of seller type switches (see replay parity)."
        ),
    }
    if not traces_only:
        (results / f"seed{seed}_summary.json").write_text(
            json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    return summary


def install_committed_traces(
    scratch_dir: Path,
    *,
    trace_names: list[str],
    manifest_name: str,
    manifest_comment: str,
    overwrite: bool = False,
) -> Path:
    """Copy buyer trace gzips from scratch into tracked results/ + new manifest."""
    if scratch_dir.resolve() == RESULTS.resolve():
        raise ValueError("scratch_dir must not be demos/esl_process/results")
    protected = {
        RESULTS / "seed0_manifest.sha256",
        RESULTS / "seed0_T300_manifest.sha256",
    }
    lines = [manifest_comment]
    for name in trace_names:
        src = scratch_dir / name
        if not src.is_file():
            raise FileNotFoundError(src)
        dst = RESULTS / name
        refuse_overwrite(dst, overwrite=overwrite)
        shutil.copy2(src, dst)
        lines.append(f"{_digest_file(dst)}  {name}")
    manifest = RESULTS / manifest_name
    refuse_overwrite(manifest, overwrite=overwrite)
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    for p in protected:
        if not p.is_file():
            raise FileNotFoundError(f"historical manifest missing: {p}")
    return manifest


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--j", type=int, default=4)
    p.add_argument("--T", type=int, default=120)
    p.add_argument("--switch-round", type=int, default=60)
    p.add_argument("--lease", type=float, default=5.0)
    p.add_argument("--cold-start-n", type=int, default=5)
    p.add_argument("--overwrite", action="store_true")
    p.add_argument(
        "--results-dir",
        type=Path,
        default=None,
        help="Write artifacts here (default: demos/esl_process/results)",
    )
    p.add_argument(
        "--runs-d3-dir",
        type=Path,
        default=None,
        help="Copy D3 traces here (default: runs/D3)",
    )
    p.add_argument(
        "--trace-tag",
        type=str,
        default="",
        help="Insert into trace filenames, e.g. _T300 for trace_seed0_T300_off.jsonl.gz",
    )
    p.add_argument(
        "--illustrative-horizon",
        action="store_true",
        help=f"Tag traces with “{ILLUSTRATIVE_HORIZON_LABEL}”",
    )
    p.add_argument("--manifest-name", type=str, default=None)
    p.add_argument(
        "--traces-only",
        action="store_true",
        help="Publish buyer traces only (illustrative horizon; no coordinator exports)",
    )
    p.add_argument(
        "--install-committed-traces",
        action="store_true",
        help="After publish, copy trace gzips from --results-dir into demos/esl_process/results/",
    )
    p.add_argument(
        "--install-manifest-comment",
        type=str,
        default="# D3 buyer traces (D4 correct r2). See notes/D4_correct_r2.md",
    )
    p.add_argument(
        "--live-dir",
        type=Path,
        default=None,
        help="Parent for coordinator live scratch (default: runs/tmp/esl-process-live)",
    )
    args = p.parse_args()
    trace_names = [
        f"trace_seed{args.seed}{args.trace_tag}_{sharing}.jsonl.gz" for sharing in ("off", "untested")
    ]
    manifest_name = args.manifest_name
    if manifest_name is None and args.results_dir is not None:
        manifest_name = (
            "seed0_T300_manifest_D4r2.sha256"
            if args.trace_tag == "_T300"
            else "seed0_manifest_D4r2.sha256"
        )
    summary = publish(
        seed=args.seed,
        j=args.j,
        t_rounds=args.T,
        switch_round=args.switch_round,
        lease_seconds=args.lease,
        cold_start_n=args.cold_start_n,
        overwrite=args.overwrite,
        results_dir=args.results_dir,
        runs_d3_dir=args.runs_d3_dir,
        trace_tag=args.trace_tag,
        demonstration_label=ILLUSTRATIVE_HORIZON_LABEL if args.illustrative_horizon else None,
        manifest_name=manifest_name,
        traces_only=args.traces_only,
        live_dir=args.live_dir,
    )
    if args.install_committed_traces:
        if args.results_dir is None:
            raise SystemExit("--install-committed-traces requires --results-dir under runs/tmp/")
        install_committed_traces(
            args.results_dir,
            trace_names=trace_names,
            manifest_name=manifest_name,
            manifest_comment=args.install_manifest_comment,
            overwrite=args.overwrite,
        )
    print(
        json.dumps(
            {
                "peak_rss_mib": summary["peak_rss_mib"],
                "wall_seconds_total": summary["wall_seconds_total"],
                "process_pids": summary.get("loopback_report", "").split("=", 1)[-1].strip()
                if "pids=" in summary.get("loopback_report", "")
                else "",
            }
        )
    )


if __name__ == "__main__":
    main()