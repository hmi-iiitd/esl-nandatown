# SPDX-License-Identifier: Apache-2.0
"""Independent M4 recomputation from the raw logs. PREREG v1.0 §4–§6.

Does not import the builder metric or the other reviewer's script.
A gap above 1e-9 between run_value and the CSV primary_pseudo_regret blocks the report.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import math
import random
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from experiments.M3_review.grok_metric import primary_pseudo_regret, run_hand_traces

RUNS = REPO / "runs" / "M4"
RESULTS = REPO / "experiments" / "M4" / "results"
OUT = Path(__file__).resolve().parent / "grok_h1.json"
CODE_SHA = "111d2ee30336668f407f47997d015b51721ec001"
RHO = {("X", 3): 0.8, ("X", 30): 0.3, ("C", 3): 0.9, ("C", 30): 0.4}
B = 10_000
GAP = 1e-9
PASSES = (
    ("primary", RESULTS / "primary.csv", None, None),
    ("ramp", RESULTS / "ramp.csv", 80, None),
    ("heldout", RESULTS / "heldout.csv", None, 0.6),
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def log_path(pass_name: str, mode: str, row: str, j: int, seed: int) -> Path:
    slug = row.replace(" ", "_")
    return RUNS / pass_name / f"{mode}_J{j}_{slug}_s{seed}.jsonl.gz"


def load_draws_and_switches(path: Path) -> list[dict]:
    events: list[dict] = []
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            event = json.loads(line)
            if event.get("kind") in ("esl_seller_switch", "esl_action_draw"):
                events.append(event)
    return events


def percentile(sorted_reps: list[float], p: float) -> float:
    """Order-statistic percentile at rank (B+1)*p, linear between neighbours."""
    n = len(sorted_reps)
    x = (n + 1) * p
    if x <= 1:
        return sorted_reps[0]
    if x >= n:
        return sorted_reps[-1]
    k = int(x)
    frac = x - k
    return sorted_reps[k - 1] * (1.0 - frac) + sorted_reps[k] * frac


def paired_sd(deltas: list[float]) -> float:
    n = len(deltas)
    mean = sum(deltas) / n
    var = sum((d - mean) ** 2 for d in deltas) / (n - 1)
    return math.sqrt(var)


def bootstrap(deltas: list[float], rng_seed: int) -> dict:
    """PREREG §5. One Random instance, then B sequential choices(range(n), k=n)."""
    n = len(deltas)
    rng = random.Random(rng_seed)
    reps = []
    for _ in range(B):
        idx = rng.choices(range(n), k=n)
        reps.append(sum(deltas[i] for i in idx) / n)
    n_le = sum(value <= 0.0 for value in reps)
    n_ge = sum(value >= 0.0 for value in reps)
    p = min(1.0, 2.0 * min((1 + n_le) / (B + 1), (1 + n_ge) / (B + 1)))
    ordered = sorted(reps)
    return {
        "n_pairs": n,
        "delta_bar": sum(deltas) / n,
        "paired_sd": paired_sd(deltas),
        "n_positive": sum(d > 0.0 for d in deltas),
        "p": p,
        "ci95": [percentile(ordered, 0.025), percentile(ordered, 0.975)],
        "tail_le_0": n_le,
        "tail_ge_0": n_ge,
        "rng_seed": rng_seed,
        "index_width": n,
    }


def contrast(cells: dict, *, pass_name: str, mode: str, j: int, rng_seed: int) -> dict:
    dropped = []
    deltas = []
    kept_esl = []
    kept_ns = []
    for seed in range(1000, 1050):
        esl = cells.get((pass_name, mode, "ESL", j, seed))
        ns = cells.get((pass_name, mode, "No-Sharing-clean", j, seed))
        if esl is None or ns is None or esl["run_value"] is None or ns["run_value"] is None:
            dropped.append(seed)
            continue
        deltas.append(ns["run_value"] - esl["run_value"])
        kept_esl.append(esl["n_kept"])
        kept_ns.append(ns["n_kept"])
    out = bootstrap(deltas, rng_seed) if deltas else {"n_pairs": 0}
    out["dropped_seeds"] = dropped
    out["deviation_over_5_dropped"] = len(dropped) > 5
    out["mean_kept_esl"] = sum(kept_esl) / len(kept_esl) if kept_esl else None
    out["mean_kept_ns"] = sum(kept_ns) / len(kept_ns) if kept_ns else None
    out["claim"] = "secondary; not in the Holm family; no claim of significance"
    return out


def h1_verdict(x: dict, c: dict) -> dict:
    px, pc = x["p"], c["p"]
    smaller, larger = (px, pc) if px <= pc else (pc, px)
    both_reject = smaller <= 0.025 and larger <= 0.05
    both_pos = x["delta_bar"] > 0.0 and c["delta_bar"] > 0.0
    both_neg = x["delta_bar"] < 0.0 and c["delta_bar"] < 0.0
    holds = both_reject and both_pos
    if holds:
        label = "holds"
    elif both_neg:
        label = "reversed"
    elif x["delta_bar"] > 0.0 and c["delta_bar"] > 0.0:
        label = "null"
    else:
        label = "mixed"
    return {
        "holm_both_reject": both_reject,
        "smaller_p": smaller,
        "larger_p": larger,
        "h1_holds": holds,
        "label": label,
    }


def main() -> None:
    which = sys.argv[1] if len(sys.argv) > 1 else "primary"
    if which not in ("primary", "ramp", "heldout"):
        raise SystemExit("usage: grok_h1.py primary|ramp|heldout")
    selected = [item for item in PASSES if item[0] == which]
    run_hand_traces()
    cells: dict[tuple, dict] = {}
    gaps: list[dict] = []
    problems: list[str] = []
    n_kept_mismatch = 0
    policy_gap = 0.0
    n_rows = 0

    for pass_name, csv_path, ramp, peak in selected:
        with csv_path.open(newline="") as handle:
            rows = list(csv.DictReader(handle))
        for row in rows:
            n_rows += 1
            mode = row["mode"]
            learner = row["row"]
            seed = int(row["seed"])
            j = int(row["J"])
            horizon = int(row["T"])
            key = (pass_name, mode, learner, j, seed)
            if key in cells:
                problems.append(f"duplicate {key}")
                continue
            if row["verdict"] != "passed":
                problems.append(f"verdict {row['verdict']} {key}")
            if row["code_sha"] != CODE_SHA:
                problems.append(f"code_sha {row['code_sha']} {key}")
            if abs(float(row["h"]) - (0.005 if pass_name == "heldout" else 0.0)) > 1e-15:
                problems.append(f"h {row['h']} {key}")
            if int(row["I"]) != 200 or horizon != 1000:
                problems.append(f"I/T {row['I']} {row['T']} {key}")
            if abs(float(row["rho"]) - RHO[(mode, j)]) > 1e-15:
                problems.append(f"rho {row['rho']} {key}")
            path = log_path(pass_name, mode, learner, j, seed)
            if not path.is_file():
                problems.append(f"missing {path}")
                continue
            digest = sha256_file(path)
            if digest != row["log_sha256"]:
                problems.append(f"sha256 {key}")
            events = load_draws_and_switches(path)
            buyers = sorted(
                {
                    str(event.get("detail", {}).get("buyer", event.get("observer", "")))
                    for event in events
                    if event.get("kind") == "esl_action_draw"
                }
            )
            sellers = [f"seller-{i}" for i in range(1, j + 1)]
            scored = primary_pseudo_regret(
                events,
                horizon=horizon,
                mode=mode,
                buyers=buyers,
                sellers=sellers,
                seller_index={name: i for i, name in enumerate(sellers, start=1)},
                emission_ramp=ramp,
                catalogue_peak=peak,
            )
            csv_primary = float(row["primary_pseudo_regret"])
            mine = scored["run_value"]
            gap = None if mine is None else abs(mine - csv_primary)
            if gap is None or gap > GAP:
                gaps.append(
                    {
                        "pass": pass_name,
                        "mode": mode,
                        "row": learner,
                        "J": j,
                        "seed": seed,
                        "mine": mine,
                        "csv": csv_primary,
                        "gap": gap,
                    }
                )
            csv_kept = int(float(row["triples_kept"]))
            if scored["n_kept"] != csv_kept:
                n_kept_mismatch += 1
            csv_policy = float(row["policy_pseudo_regret"])
            if scored["policy_run_value"] is not None:
                policy_gap = max(policy_gap, abs(scored["policy_run_value"] - csv_policy))
            cells[key] = scored
            if n_rows % 100 == 0:
                print(f"scored {n_rows}", flush=True)

    blocked = bool(gaps or problems)
    report: dict = {
        "pass": which,
        "blocked": blocked,
        "block_rule": "any |run_value - primary_pseudo_regret| > 1e-9, or a missing/mismatched log",
        "n_runs": n_rows,
        "n_gap_over_1e-9": len(gaps),
        "gaps": gaps[:20],
        "n_problems": len(problems),
        "problems": problems[:20],
        "n_kept_mismatch": n_kept_mismatch,
        "max_abs_policy_gap": policy_gap,
        "code_sha": CODE_SHA,
        "notes": [
            "H1 generators are random.Random(20261207) for mode X and random.Random(20261208) for mode C, each created once and drawn for 10000 replicates.",
            "J=3 and the extra passes repeat that procedure on new generators. They are not in the Holm family.",
            "The CI is the (B+1)*p order statistic, interpolated. The p-value is the pinned add-one formula and does not use the CI.",
            "Positive delta_bar means ESL has the lower primary regret.",
        ],
    }
    summary = f"blocked={blocked} gaps={len(gaps)} problems={len(problems)}"
    if which == "primary":
        h1_x = contrast(cells, pass_name="primary", mode="X", j=30, rng_seed=20261207)
        h1_c = contrast(cells, pass_name="primary", mode="C", j=30, rng_seed=20261208)
        h1_x["claim"] = "H1"
        h1_c["claim"] = "H1"
        verdict = h1_verdict(h1_x, h1_c)
        if h1_x.get("deviation_over_5_dropped") or h1_c.get("deviation_over_5_dropped"):
            verdict["label"] = "deviation"
            verdict["h1_holds"] = False
        report["h1"] = {"X_J30": h1_x, "C_J30": h1_c, **verdict}
        report["j3"] = {
            "X": contrast(cells, pass_name="primary", mode="X", j=3, rng_seed=20261207),
            "C": contrast(cells, pass_name="primary", mode="C", j=3, rng_seed=20261208),
        }
        summary += f" H1={verdict['label']} holds={verdict['h1_holds']}"
        print(
            f"X d={h1_x['delta_bar']:.6g} p={h1_x['p']:.6g} "
            f"C d={h1_c['delta_bar']:.6g} p={h1_c['p']:.6g}",
            flush=True,
        )
    elif which == "ramp":
        report["ramp"] = contrast(cells, pass_name="ramp", mode="X", j=30, rng_seed=20261207)
    else:
        report["heldout"] = contrast(cells, pass_name="heldout", mode="X", j=30, rng_seed=20261207)
    out = OUT.with_name(f"grok_h1_{which}.json")
    out.write_text(json.dumps(report, indent=2) + "\n")
    print(summary, flush=True)


if __name__ == "__main__":
    main()
