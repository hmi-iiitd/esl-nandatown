# M5 compatibility check

Offline-only policy: all installs and `uv build` used `--offline`. Local path installs (`upstream/nandatown`, `upstream/esl`) do not use the network.

## (a) SPDX headers on `.py` files

**Command:**

`systemd-run --user --scope -p CPUQuota=200% -p MemoryMax=8G taskset -c 6,7 .venv/bin/python experiments/M5/debug/spdx_audit.py`

**Result:** All files under `src/`, `scenarios/`, `tests/`, and `examples/` include `SPDX-License-Identifier` in the first five lines.

**Exceptions (under `experiments/`, not edited per task):**

| File | Reason |
|------|--------|
| `experiments/F3/f3_analyze.py`, `f3_sharing_regime.py`, `grok_ramp_probe.py`, `grok_reanalyze.py` | Legacy F3 scripts |
| `experiments/F4/f4_throughput.py` | Legacy F4 throughput probe |
| `experiments/M1_review/claude_parity.py` | Brain review script |
| `experiments/M2_review/claude_probe.py`, `claude_probe_c1.py` | Brain review scripts |
| `experiments/M3_review/claude_metric_check.py`, `claude_metric_ramp.py`, `claude_probe_m3c1.py`, `claude_probe_m3c2.py` | Brain review scripts |
| `experiments/M4_review/claude_h1.py`, `claude_secondaries.py` | Brain review scripts |

No edits were made under `src/` or `scenarios/`.

## (b) ESL source copies without MIT notice

**Commands:**

`rg '_update_ablation|run_categorical_cell|project_to_simplex_with_floor' --glob '*.py'`

**Result:** No vendored ESL source trees under `src/`. `src/esl_town/simplex.py` and `core.py` re-implement algorithms; they do not embed ESL’s MIT header text (Apache-2.0 project). `tests/esl_town/test_parity.py` and `test_simplex.py` **import** the `esl` package for parity checks. `experiments/F3/f3_sharing_regime.py` documents and calls ESL reference APIs by import. No file outside `THIRD_PARTY_NOTICES.md` contains a full copy of `upstream/esl/LICENSE` without attribution.

## (c) `THIRD_PARTY_NOTICES.md` vs `upstream/esl/LICENSE`

**Command:**

`systemd-run --user --scope -p CPUQuota=200% -p MemoryMax=8G taskset -c 6,7 .venv/bin/python experiments/M5/debug/compare_esl_license.py`

**Result:** Text inside the fenced block matches `upstream/esl/LICENSE` except the file on disk has one trailing newline (1413 bytes) and the quoted block omits that final newline (1412 bytes). Body text is otherwise identical.

## (d) Dry-run install in `runs/tmp/m5_venv` (offline)

**Commands:**

```text
uv venv runs/tmp/m5_venv --python 3.12
uv pip install --python runs/tmp/m5_venv/bin/python --offline -e upstream/nandatown
uv pip install --python runs/tmp/m5_venv/bin/python --offline -e ".[dev]"
```

**Parity extra:** `uv pip install --offline -e ".[dev,parity]"` fails in a fresh venv (`esl==1.0.0` not in the uv cache with `--offline`). **Parity extra not installable offline in a fresh venv; parity tests verified in the main `.venv`.** Do not rely on `[parity]` for offline dry-run installs.

For the dry-run test suite, `m5_venv` was completed with local path installs only where needed for collection (`numpy` from cache; `upstream/esl` editable for parity tests when running full `tests/`). The intended offline path for adopters is `nandatown` + `.[dev]` from local/upstream paths.

- Test run: `runs/tmp/m5_venv/bin/python -m pytest tests/ examples/minimal_esl_market/test_example.py -q` → **69 passed** (with local `upstream/esl` present for parity modules).
- Example: `runs/tmp/m5_venv/bin/python examples/minimal_esl_market/run_example.py` → `verdict=passed`.

**Main `.venv` parity check:**

`systemd-run --user --scope -p CPUQuota=200% -p MemoryMax=8G taskset -c 6,7 .venv/bin/python -m pytest tests/esl_town/test_parity.py -q` → **7 passed**.

## (e) Upstream NANDA Town tree and tests

**Commands:**

`git -C upstream/nandatown status --porcelain`

**Result:** empty (clean).

**Command:**

`systemd-run --user --scope -p CPUQuota=200% -p MemoryMax=8G taskset -c 6,7 .venv/bin/python -m pytest upstream/nandatown/tests -q`

**Result:** **1864 passed, 1 skipped** (matches F1 baseline; esl-town editable-installed in main `.venv`).

## (f) Python versions

- **3.12:** tested (m5_venv and main `.venv`).
- **3.11:** untested.

## `uv build` (offline)

**Command:**

`uv build --offline --out-dir runs/tmp/m5_dist`

**Result:** Success after `pyproject.toml` fixes (`license-files` array; removed superseded Apache license classifier).

**Artifacts:** `runs/tmp/m5_dist/esl_town-0.1.0.tar.gz`, `esl_town-0.1.0-py3-none-any.whl` (not committed).

**sdist root contains:** `LICENSE`, `THIRD_PARTY_NOTICES.md`, `README.md`, `pyproject.toml`, `src/esl_town/…`

**Wheel contains:** `esl_town-0.1.0.dist-info/licenses/LICENSE`, `esl_town-0.1.0.dist-info/licenses/THIRD_PARTY_NOTICES.md`, plus package modules under `esl_town/`.

## Pin check

**Command:**

`git diff 029570e -- src scenarios experiments/M3/metrics.py experiments/M3/run_cell.py`

**Result:** empty.