# Integrating ESL into NANDA Town

This project adds ESL **out of tree**: NANDA Town’s upstream repository is not modified. Integration uses Town’s public **plugin** and **validator** registration APIs only.

## Plugin loading

1. YAML lists `plugin_files` (see `scenarios/esl_market.yaml`).
2. Before `build_engine`, call `nandatown.sim.runner.load_plugin_files` on those paths.
3. `scenarios/esl_market_plugins.py` imports `esl_town.town.roles` and `esl_town.town.validator`, which register Town roles and the `esl_market` validator via decorators.

No fork of `nandatown` is required; consumers install both packages and point `plugin_files` at this repo’s plugin module.

## Roles

| Role | Purpose |
|------|---------|
| `esl_market` | Round clock, matching (mode X assignment or mode C slates), seller type switches, emissions |
| `esl_seller` | Good/poor/defect signals and payoffs for a seller index |
| `esl_buyer` | One PRD row (`learner` config): belief updates, prototype flush, action draw |
| `esl_dictionary` | Optional shared dictionary for `ESL-population` |

## Event kinds (`esl_*`)

Emitted on the Town trace (see `src/esl_town/town/roles.py`):

- `esl_theta_init` — buyer (or population) initial prototype logits  
- `esl_matching` — per-round buyer–seller assignments or candidate slates  
- `esl_seller_switch` — seller type change at switch rounds  
- `esl_signal_emitted` — W=1 observable signal from seller  
- `esl_belief_update` — Bayes step on learning rows  
- `esl_prototype_flush` — M-batch prototype gradient step  
- `esl_action_draw` — logit action choice (λ on utilities only)  
- `esl_trade_request` / `esl_trade_response` / `esl_trade_outcome` — encounter protocol  

## Validator (`validator: esl_market`)

Registered in `src/esl_town/town/validator.py`. Stages (all must `passed` for a valid run):

| Stage | Checks |
|-------|--------|
| `esl_decision_replay` | Action draws and RNG streams replay from events |
| `esl_chain_integrity` | Event order and cross-references |
| `esl_replay_equations` | Bayes and prototype steps vs recomputation |
| `esl_buyer_theta_init` | One init event per configured buyer |
| `esl_round_schedule` | One `esl_matching` per round 1…T |
| `esl_action_round_coverage` | Action draws cover assigned/opportunity rounds |
| `esl_switch_schedule` | Switches match `precompute_switches` |
| `esl_outcome_observe_consistency` | Outcomes align with signals and learning rows |
| `esl_emission_type_schedule` | Emissions follow type and ramp/catalogue options |

Run validation with `nandatown.sim.validators.evaluate_scenario(spec, run_id, events)` after `engine.run()`.

## Scenario YAML keys

**Market agent (`esl_market` config):**

- `market_seed` — drives `derive_rng` for CRN (integer; dev examples use 0; confirmatory uses 1000–1049)  
- `T` — horizon (confirmatory: 1000)  
- `switch_interval` — I (confirmatory: 200)  
- `switch_hazard` — h (primary: 0; held-out extra pass may use 0.005)  
- `mode` — `X` (assigned seller) or `C` (three-candidate slate)  
- `buyers`, `sellers` — agent name lists (J = len(sellers))  
- `n_candidates` — mode C slate size (default 3)  
- `emission_ramp` — optional int (e.g. 80): linear ramp from uniform to mature catalogue  
- `catalogue_peak` — optional float (e.g. 0.6): blurred mature catalogue peak  

**Buyer agent (`esl_buyer` config):**

- `learner` — row name (see below)  
- `lambda`, `K`, `A`, `M`, `gamma`, `eta` — PRD §3 hyperparameters  
- `rho` — Recency only (frozen per mode and J in preregistration)  
- `mode` — `X` or `C` (must match market)

**Validator field:** top-level `validator: esl_market`.

## Rows (`learner`)

Mode **X** (7): ESL, No-Sharing-clean, Fixed-K, Dirichlet, Recency, Native reputation, ESL-population.  
Mode **C** adds **Stock memory-lock**.

Confirmatory Recency ρ is fixed per (mode, J) in `preregistration/PREREG.md` §2.

## Equations and paper mapping

Core update rules live in `src/esl_town/core.py`:

- **Eq. (1)** — Bayes belief update with simplex floor δ (`bayes_step`, `project_to_simplex_with_floor`)  
- **Eq. (2)** — batch prototype gradient at the pre-update belief (`prototype_gradient`, `replay_prototype_flush`)  

Algorithm 1 semantics used here are observed-only batches, no terminal flush, and constant γ. The confirmatory schedule is `preregistration/PREREG.md` §2.

## Metrics and experiments

Numerical results are in `reports/CLAIMS.md` and `reports/M4_report.md`.