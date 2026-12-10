# M4 integrity report

## 0. CSV duplicate keys (resume append semantics)

If a cell is re-run on resume, a second row is appended; analysis uses the **last** row per key.

- `primary.csv`: duplicate key extra rows = **0** (expected 0)
- `ramp.csv`: duplicate key extra rows = **0** (expected 0)
- `heldout.csv`: duplicate key extra rows = **0** (expected 0)

## 1. Pass summary

### primary
- Expected runs: 1500
- Completed unique keys: 1500
- Passed: 1500
- Code SHA: `111d2ee30336668f407f47997d015b51721ec001`
- Command: `systemd-run --user --scope -p CPUQuota=200% -p MemoryMax=8G taskset -c 6,7 .venv/bin/python /home/research-ai/Research/esl_nandatown/experiments/M4/confirm.py --pass primary --out /home/research-ai/Research/esl_nandatown/experiments/M4/results/primary.csv`
- Start / end (UTC): 2026-12-08T04:36:23Z / 2026-12-08T06:37:58Z
- Total log size (bytes): 2569716007

### ramp
- Expected runs: 100
- Completed unique keys: 100
- Passed: 100
- Code SHA: `111d2ee30336668f407f47997d015b51721ec001`
- Command: `systemd-run --user --scope -p CPUQuota=200% -p MemoryMax=8G taskset -c 6,7 .venv/bin/python /home/research-ai/Research/esl_nandatown/experiments/M4/confirm.py --pass ramp --out /home/research-ai/Research/esl_nandatown/experiments/M4/results/ramp.csv`
- Start / end (UTC): 2026-12-08T06:38:10Z / 2026-12-08T06:48:53Z
- Total log size (bytes): 375702336

### heldout
- Expected runs: 100
- Completed unique keys: 100
- Passed: 100
- Code SHA: `111d2ee30336668f407f47997d015b51721ec001`
- Command: `systemd-run --user --scope -p CPUQuota=200% -p MemoryMax=8G taskset -c 6,7 .venv/bin/python /home/research-ai/Research/esl_nandatown/experiments/M4/confirm.py --pass heldout --out /home/research-ai/Research/esl_nandatown/experiments/M4/results/heldout.csv`
- Start / end (UTC): 2026-12-08T06:49:02Z / 2026-12-08T06:59:53Z
- Total log size (bytes): 380141254

## 2. Kept triples (counts only; last row per key)

- `heldout` X J=30 `ESL`: zero_kept=0, triples_kept min/median/max=284/323/348 (n=50)
- `heldout` X J=30 `No-Sharing-clean`: zero_kept=0, triples_kept min/median/max=284/323/348 (n=50)
- `primary` C J=3 `Dirichlet`: zero_kept=0, triples_kept min/median/max=48/48/48 (n=50)
- `primary` C J=3 `ESL`: zero_kept=0, triples_kept min/median/max=48/48/48 (n=50)
- `primary` C J=3 `ESL-population`: zero_kept=0, triples_kept min/median/max=48/48/48 (n=50)
- `primary` C J=3 `Fixed-K`: zero_kept=0, triples_kept min/median/max=48/48/48 (n=50)
- `primary` C J=3 `Native reputation`: zero_kept=0, triples_kept min/median/max=48/48/48 (n=50)
- `primary` C J=3 `No-Sharing-clean`: zero_kept=0, triples_kept min/median/max=48/48/48 (n=50)
- `primary` C J=3 `Recency`: zero_kept=0, triples_kept min/median/max=48/48/48 (n=50)
- `primary` C J=3 `Stock memory-lock`: zero_kept=0, triples_kept min/median/max=48/48/48 (n=50)
- `primary` C J=30 `Dirichlet`: zero_kept=0, triples_kept min/median/max=480/480/480 (n=50)
- `primary` C J=30 `ESL`: zero_kept=0, triples_kept min/median/max=480/480/480 (n=50)
- `primary` C J=30 `ESL-population`: zero_kept=0, triples_kept min/median/max=480/480/480 (n=50)
- `primary` C J=30 `Fixed-K`: zero_kept=0, triples_kept min/median/max=480/480/480 (n=50)
- `primary` C J=30 `Native reputation`: zero_kept=0, triples_kept min/median/max=480/480/480 (n=50)
- `primary` C J=30 `No-Sharing-clean`: zero_kept=0, triples_kept min/median/max=480/480/480 (n=50)
- `primary` C J=30 `Recency`: zero_kept=0, triples_kept min/median/max=480/480/480 (n=50)
- `primary` C J=30 `Stock memory-lock`: zero_kept=0, triples_kept min/median/max=480/480/480 (n=50)
- `primary` X J=3 `Dirichlet`: zero_kept=0, triples_kept min/median/max=48/48/48 (n=50)
- `primary` X J=3 `ESL`: zero_kept=0, triples_kept min/median/max=48/48/48 (n=50)
- `primary` X J=3 `ESL-population`: zero_kept=0, triples_kept min/median/max=48/48/48 (n=50)
- `primary` X J=3 `Fixed-K`: zero_kept=0, triples_kept min/median/max=48/48/48 (n=50)
- `primary` X J=3 `Native reputation`: zero_kept=0, triples_kept min/median/max=48/48/48 (n=50)
- `primary` X J=3 `No-Sharing-clean`: zero_kept=0, triples_kept min/median/max=48/48/48 (n=50)
- `primary` X J=3 `Recency`: zero_kept=0, triples_kept min/median/max=48/48/48 (n=50)
- `primary` X J=30 `Dirichlet`: zero_kept=0, triples_kept min/median/max=373/384.5/396 (n=50)
- `primary` X J=30 `ESL`: zero_kept=0, triples_kept min/median/max=373/384.5/396 (n=50)
- `primary` X J=30 `ESL-population`: zero_kept=0, triples_kept min/median/max=373/384.5/396 (n=50)
- `primary` X J=30 `Fixed-K`: zero_kept=0, triples_kept min/median/max=373/384.5/396 (n=50)
- `primary` X J=30 `Native reputation`: zero_kept=0, triples_kept min/median/max=373/384.5/396 (n=50)
- `primary` X J=30 `No-Sharing-clean`: zero_kept=0, triples_kept min/median/max=373/384.5/396 (n=50)
- `primary` X J=30 `Recency`: zero_kept=0, triples_kept min/median/max=373/384.5/396 (n=50)
- `ramp` X J=30 `ESL`: zero_kept=0, triples_kept min/median/max=373/384.5/396 (n=50)
- `ramp` X J=30 `No-Sharing-clean`: zero_kept=0, triples_kept min/median/max=373/384.5/396 (n=50)

## 3. Recency ρ and confirmatory seeds

- Every Recency row: ρ matches PREREG §2 (X J=3 0.8, X J=30 0.3, C J=3 0.9, C J=30 0.4).
- Every row: seed ∈ {1000, …, 1049}.

## 4. Pin check `git diff 029570e`

```

```
