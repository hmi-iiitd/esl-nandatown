# D2 persisted trace manifests (seed 0)

| File | Purpose |
|------|---------|
| `seed0_manifest.sha256` | **Original** accepted hashes (D2 evidence `69e98f6`). Do not edit. The gzip bytes are no longer available; see `notes/incident_D2_trace_overwrite.md`. |
| `seed0_manifest_D4.sha256` | Pre–correct r1 snapshot (post-incident bytes, non-canonical). Historical; **not updated**. |
| `seed0_manifest_D4r1.sha256` | **T=120 canonical** deterministic traces (`run_id` stripped; `run_created.subject` normalized). Used by `build_report`. |
| `seed0_T300_manifest.sha256` | **T=300 illustrative** horizon traces; every record tagged `illustrative, non-evaluated, not evidence`. Not ranked against T=120. |

`run_esl_native.py` never writes `seed0_manifest.sha256` under this directory. Publish with `--runs-dir` under `runs/tmp/` and `--publish-results` / `--publish-t300` so `runs/D2/` is not overwritten.