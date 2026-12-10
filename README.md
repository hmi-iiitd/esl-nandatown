# esl-nandatown — v0.1.0 Research Preview

**Epistemic Social Learning (ESL)** integrated with [NANDA Town](https://nandatown.projectnanda.org/) as an out-of-tree research package: a pure-Python ESL core, deployment adapters, and two localhost demonstrations (Lab and loopback processes). This preview is an integration artifact, not a new scientific paper.

## Install (Python 3.12 tested; 3.11 untested)

Clone NANDA Town at commit **`e0f62125057dbbcf87d4c07c34f458e0656ae480`** (`nandatown==0.2.0`), then:

```bash
uv venv .venv --python 3.12
uv pip install -e /path/to/nandatown
uv pip install -e ".[dev,town]"
```

See `docs/ADOPTION.md` for roles, sharing labels, and limits. Scratch reproduction commands are in `docs/DEMO.md`.

## What this preview contains

| Area | Path |
|------|------|
| ESL core + Town scenario | `src/esl_town/`, `scenarios/` |
| Deployment adapter | `src/esl_deploy/` |
| Minimal example | `examples/minimal_esl_market/` |
| Demonstrations (J=4, seed 0) | `demos/esl_native/`, `demos/esl_process/`, `demos/report/` |
| Signed claims | `reports/CLAIMS.md` |
| Technical summary | `reports/TECHNICAL_REPORT.md` |

Confirmatory results (**1,500** primary runs at J=3 and J=30, plus **100** ramp and **100** held-out runs; J=30 sharp synchronous switches on the primary H1 cells only; held-out blur **0.6** and hazard **0.005**) are in `reports/CLAIMS.md`. The J=4 demos are **not** that evaluation.

## Citation

Prefer the ESL paper (arXiv:2611.27545); see `CITATION.cff`. ESL is **not** NANDA Town's default trust or partner-selection layer.

## Licence

Apache-2.0 (`LICENSE`). ESL reference code is MIT (`THIRD_PARTY_NOTICES.md`).

> Development, the 1,700-run evaluation, the recomputation, and the release review were done by AI agents. Composer 2.5 wrote the code and ran the confirmatory jobs. Claude Opus 5.5 and Grok 4.7 recomputed and signed the results. Codex (`gpt-6.2-sol`) reviewed the release. No independent human evaluation was done. The PI is responsible for publication. The record is `AI_USE.md`. The phrase "both brains" in `reports/CLAIMS.md` means these two AI agents.