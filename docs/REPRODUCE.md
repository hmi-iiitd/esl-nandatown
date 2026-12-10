# Reproducing the preview

This archive has no `.git`. Commit `029570e` is the development-repository methodology pin. It is not a command you can run here.

Scientific conclusions are in `reports/CLAIMS.md` and `reports/M4_report.md`. The preregistration is `preregistration/PREREG.md`. Who did the work is `AI_USE.md`.

## Install

Clone NANDA Town separately at `e0f62125057dbbcf87d4c07c34f458e0656ae480` (`nandatown==0.2.0`). Python 3.12 is the tested interpreter.

```bash
uv venv .venv --python 3.12
uv pip install -e /path/to/nandatown
uv pip install -e ".[dev,town]"
```

## Evidence in this archive

| File | What it is |
|------|------------|
| `experiments/M4/results/primary.csv` | 1,500 primary rows |
| `experiments/M4/results/ramp.csv` | 100 ramp rows |
| `experiments/M4/results/heldout.csv` | 100 held-out rows |
| `experiments/M4/results/primary_logs.sha256` | Manifest for the primary logs |
| `experiments/M4/results/ramp_logs.sha256` | Manifest for the ramp logs |
| `experiments/M4/results/heldout_logs.sha256` | Manifest for the held-out logs |
| `experiments/M4/results/M4_integrity.md` | Integrity note for those three passes |

The event logs are not in the archive. Their sizes are 2,569,716,007 bytes (primary), 375,702,336 bytes (ramp), and 380,141,254 bytes (held-out). A manifest line looks like `runs/M4/primary/X_J30_Native_reputation_s1025.jsonl.gz`. From the archive root, `sha256sum -c` on each of the three manifests reports missing files until those logs are supplied. That missing-file result is expected for this preview.

## Recomputation

Grok 4.7 and Claude Opus 5.5 are the two AI agents named in `AI_USE.md`. Their recomputation scripts are in this archive. Both require the event logs above.

```bash
python experiments/M4_review/claude_h1.py primary
python experiments/M4_review/grok_h1.py
```

`experiments/M4_review/grok_h1.py` imports `experiments/M3_review/grok_metric.py`. Without the logs, `claude_h1.py` reads the CSV and the manifest and then stops on the first missing log file.