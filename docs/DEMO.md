# ESL × NANDA Town demonstrations (D2 + D3 + D4 reports)

All simulation and test commands use the project wrapper (cores 6–7, 8 GB scope).

Set **`ROOT`** to the checkout you are using and **`PY`** to that checkout’s venv Python:

```bash
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="$ROOT/.venv/bin/python"
WRAP='systemd-run --user --scope -p CPUQuota=200% -p MemoryMax=8G taskset -c 6,7'
```

Use an existing project venv (`source "$ROOT/.venv/bin/activate"`) or install Town extras offline:

```bash
uv pip install --offline -e "$ROOT[town]"
```

Reproduction below writes only under **`$ROOT/runs/tmp/`** (never under `demos/*/results/`).

## D2 — native Lab (`esl_native`)

Runs sharing **off** then **untested** at seed 0 (J=4, T=120, switch round 60) into scratch, verifies bytes against the committed manifest, then builds HTML:

```bash
SCRATCH="$ROOT/runs/tmp/demo-repro"
rm -rf "$SCRATCH/d2" "$SCRATCH/report"
mkdir -p "$SCRATCH/d2" "$SCRATCH/report"
$WRAP bash -c "$PY $ROOT/demos/esl_native/run_esl_native.py 0 --runs-dir $SCRATCH/d2 && $PY -m demos.report.build_report --only esl_native --d2-dir $SCRATCH/d2 --out-dir $SCRATCH/report"
```

- **Scratch traces:** `$SCRATCH/d2/seed0_{off,untested}.jsonl.gz`
- **Manifest (byte verification):** `demos/esl_native/results/seed0_manifest_D4r1.sha256` (see `MANIFESTS.md`)
- **HTML output:** `$SCRATCH/report/esl_native_seed0.html`

`run_esl_native.py` refuses to overwrite existing files unless `--overwrite` is passed. Regenerating committed snapshots is a maintainer step (`--publish-results --overwrite`), not part of reproduction.

**Expected scale (accepted D2 evidence):** ~0.05–0.06 s wall per configuration, ~38–44 MB peak RSS per run, ~73 KB gzip per trace (~1 MB JSONL uncompressed).

## D3 — localhost Track (`esl_process`)

Runs both sharings into scratch, verifies buyer trace bytes against the committed manifest, then builds HTML (coordinator event exports are not byte-reproducible; reproduction checks traces only):

```bash
SCRATCH="$ROOT/runs/tmp/demo-repro"
rm -rf "$SCRATCH/d3" "$SCRATCH/report" "$SCRATCH/live"
mkdir -p "$SCRATCH/d3" "$SCRATCH/report" "$SCRATCH/live"
$WRAP bash -c "$PY -m demos.esl_process.run_evidence --seed 0 --j 4 --T 120 --switch-round 60 --lease 5.0 --cold-start-n 5 --results-dir $SCRATCH/d3 --runs-d3-dir $SCRATCH/d3 --live-dir $SCRATCH/live && $PY -m demos.report.build_report --only esl_process --d3-trace-dir $SCRATCH/d3 --d3-traces-only --out-dir $SCRATCH/report"
```

The coordinator database is created under `--live-dir` (a temporary subdirectory) and removed when the command exits.

- **Scratch traces:** `$SCRATCH/d3/trace_seed0_{off,untested}.jsonl.gz`
- **Committed reference:** `demos/esl_process/results/seed0_manifest_D4r2.sha256` (trace entries only for repro; see `MANIFESTS.md`)
- **HTML output:** `$SCRATCH/report/esl_process_seed0.html`

**Expected scale (accepted D3 evidence, b4a54ee):** ~46 s wall for both sharings, ~297 MiB whole-tree peak RSS; buyer trace gzip ~34 KB per sharing (see `seed0_summary.json`).

## Reports only (no rerun)

If traces already match the committed manifests:

```bash
SCRATCH="$ROOT/runs/tmp/demo-repro"
mkdir -p "$SCRATCH/report"
$WRAP $PY -m demos.report.build_report --out-dir "$SCRATCH/report"
```

## Tests

```bash
$WRAP $PY -m pytest $ROOT/tests/demos/test_report.py -q
```

Reports are **local static files** (no server, no CDN, no network). Open the HTML in a browser from disk.