# Adopting ESL in NANDA Town (local package)

This document describes the **deployment layer** already in this repository. It does not add experiments, change the ESL learner, or restate confirmatory results beyond the signed claims box.

## What `esl_deploy` is

`src/esl_deploy/` wraps the research learner for scripted buyers in Town:

- **`PartnerSelector`** (`selector.py`) — cold-start policy, logit partner choice, and persistence hooks used by the native Lab buyer and the process-track buyer.
- **`SharingMode`** — `off`, `untested`, or `asserted`. Sharing is **off unless** the scenario supplies a **`RegimeAssertion`** that passes structural validation for the preregistered J=30 regime (`config.py`: J=30, synchronous switches, sharp catalogue peak 0.8).
- **Sharing labels** (stored on `esl_native_*` trace records):
  - `sharing: off, reason: regime_not_asserted`
  - `sharing: on (untested regime: no evidence of benefit; see CLAIMS.md)`
  - `sharing: on (asserted regime)`

The D2/D3 demonstrations use **sharing off** and **sharing untested** at **J=4**. They do **not** assert the J=30 regime; untested is an explicit labelled override, not evidence that sharing helps in that demo.

## Roles and entry points (already implemented)

| Track | Roles / modules |
|-------|-----------------|
| **Lab (native)** | `esl_native_buyer`, `typed_seller`, `esl_native_coordinator` in `demos/esl_native/plugins.py`; scenario YAML under `demos/esl_native/`. |
| **Process (loopback)** | `demos/esl_process/buyer_process.py`, `demos/esl_process/seller_process.py`, orchestrated by `demos/esl_process/driver.py` on **`127.0.0.1` only** (no public bind). |

Both tracks replay and validate buyer traces with the same ESL equations as `src/esl_town/`.

## Install

Use the README install block (Python **3.12** tested; **3.11** untested):

```bash
uv venv .venv --python 3.12
uv pip install -e /path/to/nandatown
uv pip install -e ".[dev,town]"
```

Pin the local NANDA Town clone to **`e0f62125057dbbcf87d4c07c34f458e0656ae480`** (`tests/test_town_pin.py`). Offline install expectations and upstream test counts are recorded in `reports/M5_compat_check.md`. Do not invent a separate install path.

## Demonstration

- **Commands:** `docs/DEMO.md` (wrapper: `systemd-run --user --scope … taskset -c 6,7`).
- **HTML:** `demos.report.build_report` reads **committed** traces under `demos/esl_native/results/` and `demos/esl_process/results/` (manifest-verified) and writes static pages. Pre-built pages for maintainers: `reports/demo/`.
- **Fresh runs** write only under `runs/tmp/` (see `docs/DEMO.md`). Do **not** pass `--overwrite` onto `demos/*/results/`, `runs/D2/`, or `runs/D3/`.

## Limits (read before citing any number)

- Signed scientific claims live **only** in `reports/CLAIMS.md` (J=30 confirmatory design). The demonstrations are **J=4**, **seed 0**; they are **not** the J=30 result.
- Sharing **untested** carries the label `sharing: on (untested regime: no evidence of benefit; see CLAIMS.md)` and is **not ranked** against sharing off in the HTML.
- **T=300** traces and panels are tagged **`illustrative, non-evaluated, not evidence`**; they are not scored, ranked, or recovery evidence.
- ESL is **not** offered as Town's default trust, reputation, or partner-selection layer (`docs/PROPOSAL.md`).