# D3 persisted trace manifests (seed 0)

| File | Role |
|------|------|
| `seed0_manifest.sha256` | **Original** D3 evidence (T=120 traces + coordinator event exports). Do not edit. Historical byte reference for traces before D4 r2. |
| `seed0_T300_manifest.sha256` | **T=300 illustrative** traces before D4 r2 (`trace_seed0_T300_*.jsonl.gz`). Do not edit. |
| `seed0_manifest_D4r2.sha256` | **T=120 buyer traces** after D4 r2: buyer emits `esl_native_selector_config` from selector state. Used by `build_report` and `docs/DEMO.md` reproduction. |
| `seed0_T300_manifest_D4r2.sha256` | **T=300 illustrative buyer traces** after D4 r2 (same selector_config change). Not ranked against T=120. |

Coordinator event exports (`events_seed0_*.json.gz`) and `seed0_summary.json` are unchanged from the original D3 publish; only buyer trace gzips listed in the D4r2 manifests were regenerated.