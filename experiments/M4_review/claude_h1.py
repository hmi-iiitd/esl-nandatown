"""Claude Brain, M4 independent recomputation of H1 (PREREG v1.0 §4-§5) from raw event logs.

Reviewer-written. Imports nothing from src/ or experiments/M3: reads the gzip JSONL logs as plain dicts,
takes the seller types from the recorded switch events, and uses the PRD §4 catalogue and payoffs typed here.
Checks every log's sha256 against the builder's manifest and every run value against the builder's CSV (gap > 1e-9 = BLOCK).
Usage: .venv/bin/python experiments/M4_review/claude_h1.py [primary|ramp|heldout]
"""
import csv, gzip, hashlib, json, random, statistics, sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PASS = sys.argv[1] if len(sys.argv) > 1 else "primary"
MATURE = {0: (.8, .1, .1), 1: (.1, .8, .1), 2: (.1, .1, .8)}
BLUR = {0: (.6, .2, .2), 1: (.2, .6, .2), 2: (.2, .2, .6)}
PAY = [(1.0, -0.4, -1.0), (0.2, 0.6, -0.5), (0.0, 0.0, 0.0)]  # direct, escrow, decline
RAMP = 80 if PASS == "ramp" else None
CAT = BLUR if PASS == "heldout" else MATURE
T = 1000


def eu(p, u):
    return sum(a * b for a, b in zip(p, u))


def true_probs(typ, age):
    q = CAT[typ]
    if RAMP is None:
        return q
    r = min(age / RAMP, 1.0)
    return tuple((1 - r) / 3 + r * x for x in q)


def run_value(path, mode):
    sw = {}  # seller -> sorted [(round, new_type)]
    match, draws = {}, []
    with gzip.open(path, "rt") as f:
        for line in f:
            e = json.loads(line)
            k, d = e["kind"], e["detail"]
            if k == "esl_seller_switch":
                sw.setdefault(d["seller"], []).append((int(d["round"]), int(d["new_type"])))
            elif k == "esl_matching":
                match[int(d["round"])] = d["assignments"]
            elif k == "esl_action_draw":
                draws.append((e["observer"], int(d["round"]), d))
    for s in sw:
        sw[s].sort()

    def state(s, r):  # (switch round t*, type, age) at round r, or None before the first switch
        cur = None
        for t0, ty in sw.get(s, []):
            if t0 <= r:
                cur = (t0, ty)
            else:
                break
        return None if cur is None else (cur[0], cur[1], r - cur[0])

    triples = {}
    for b, r, d in draws:
        a = match[r][b]
        if mode == "X":
            s = a["assigned"]; st = state(s, r)
            if st is None:
                continue
            ut = [eu(true_probs(st[1], st[2]), PAY[k]) for k in range(3)]
            loss = max(ut) - ut[int(d["action"])]
            triples.setdefault((b, s, st[0]), []).append(loss)
        else:
            cands = a["candidates"]; sts = [state(c, r) for c in cands]
            if any(x is None for x in sts):
                # oracle needs every candidate's true emissions; before a seller's first switch its type is the initial type
                sts = [x if x is not None else ("pre", init_type(c, sw), int(r) - 1) for c, x in zip(cands, sts)]
            ut = [eu(true_probs(x[1], x[2]), PAY[0]) for x in sts]
            loss = max(ut) - ut[int(d["picked_index"])]
            for c, x in zip(cands, sts):
                if x[0] != "pre":
                    triples.setdefault((b, c, x[0]), []).append(loss)
    vals = [sum(v) / len(v) for v in triples.values() if len(v) >= 5]
    return (sum(vals) / len(vals) if vals else None), len(vals)


def init_type(seller, sw):
    # Only reached in mode C at h=0 for rounds before round 200; every seller's first switch is +1 mod 3 at round I=200
    # (primary/ramp). The type before it is therefore (first new_type - 1) mod 3.
    if PASS == "heldout":
        raise SystemExit("heldout is mode X only")
    return (sw[seller][0][1] - 1) % 3


def boot(deltas, seed):
    rng = random.Random(seed); B = 10000; n = len(deltas); stats = []
    for _ in range(B):
        idx = rng.choices(range(n), k=n)
        stats.append(sum(deltas[i] for i in idx) / n)
    le = sum(1 for x in stats if x <= 0); ge = sum(1 for x in stats if x >= 0)
    p = min(1.0, 2 * min((1 + le) / (B + 1), (1 + ge) / (B + 1)))
    stats.sort()
    return p, (stats[int(0.025 * B) - 1], stats[int(0.975 * B) - 1]), stats


def main():
    res = REPO / "experiments/M4/results"
    manifest = {}
    for line in (res / f"{PASS}_logs.sha256").read_text().splitlines():
        h, p = line.split("  ", 1); manifest[p] = h
    rows = list(csv.DictReader((res / f"{PASS}.csv").open()))
    keys = [(r["mode"], r["row"], int(r["seed"]), int(r["J"])) for r in rows]
    print(f"pass={PASS} csv rows={len(rows)} unique keys={len(set(keys))} manifest={len(manifest)}")
    mine, maxgap, bad_sha = {}, 0.0, 0
    for r in rows:
        key = (r["mode"], r["row"], int(r["seed"]), int(r["J"]))
        rel = f"runs/M4/{PASS}/{r['mode']}_J{r['J']}_{r['row'].replace(' ', '_')}_s{r['seed']}.jsonl.gz"
        h = hashlib.sha256((REPO / rel).read_bytes()).hexdigest()
        if h != manifest.get(rel) or h != r["log_sha256"]:
            bad_sha += 1
        v, n = run_value(REPO / rel, r["mode"])
        mine[key] = (v, n)
        theirs = float(r["primary_pseudo_regret"])
        gap = abs(v - theirs) if v is not None else float("inf")
        maxgap = max(maxgap, gap)
        if gap > 1e-9 or n != int(float(r["triples_kept"])):
            print(f"BLOCK gap {key}: claude={v!r} builder={theirs!r} kept {n}/{r['triples_kept']}")
    print(f"sha mismatches={bad_sha}  max |claude-builder| run value = {maxgap:.3e}")

    seeds = list(range(1000, 1050))
    js = (30, 3) if PASS == "primary" else (30,)
    modes = ("X", "C") if PASS == "primary" else ("X",)
    out = {}
    for J in js:
        for mode in modes:
            d = [mine[(mode, "No-Sharing-clean", s, J)][0] - mine[(mode, "ESL", s, J)][0] for s in seeds]
            bseed = 20261207 if mode == "X" else 20261208
            p, ci, _ = boot(d, bseed)
            out[(mode, J)] = (statistics.mean(d), p, ci, statistics.stdev(d), sum(1 for x in d if x > 0))
            kE = [mine[(mode, "ESL", s, J)][1] for s in seeds]; kN = [mine[(mode, "No-Sharing-clean", s, J)][1] for s in seeds]
            print(f"{PASS} mode {mode} J={J}: dbar={out[(mode, J)][0]:+.6f} p={p:.5f} CI=[{ci[0]:+.6f}, {ci[1]:+.6f}] "
                  f"pairedSD={out[(mode, J)][3]:.6f} seeds NS>ESL={out[(mode, J)][4]}/50 kept ESL mean {statistics.mean(kE):.1f} NS {statistics.mean(kN):.1f}")
    if PASS == "primary":
        (dx, px, *_), (dc, pc, *_) = out[("X", 30)], out[("C", 30)]
        lo, hi = sorted([px, pc])
        holm = lo <= 0.025 and hi <= 0.05
        print(f"H1 (J=30, Holm): both reject={holm}; both dbar>0={dx > 0 and dc > 0}; H1 holds={holm and dx > 0 and dc > 0}")


if __name__ == "__main__":
    main()
