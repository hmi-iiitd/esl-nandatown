# Preregistration — ESL partner modelling in NANDA Town (M4 confirmatory)

**Status:** FROZEN v1.0, 2026-12-08. Rules text is v0.4 (e9ea5b4, accepted by both brains, Grok 7df8236). v1.0 fills only the placeholders: ρ from the §7 pre-freeze check (6992530), the analysis pin, the B12 implementation notes and the sign-off, and corrects one stale implementation note in §6 item 8 (Grok 30898f9: the drawn-action secondaries were aligned by B11). The ρ boundary at mode X, J=30 was escalated under §2 and the PI chose to freeze 0.3 (decision (A), 2026-12-08, `notes/PI_escalation_rho_boundary.md`). History: DRAFT v0.4 by Claude Brain, 2026-12-08 (v0.1 15cbfa5 + Grok review fixes 1–6 + Grok v0.2 check b4d1a44 (§6.9 log-loss clause) + widened Recency ρ grid agreed by both brains (Grok 3bcb09c), `notes/grok_prereg_review.md`, 5c263e5). Both brains have signed §10 and the joint written C2 confirmation (PI condition C2), **before the first confirmatory run**.
**Governs:** PRD v0.2 §6 (approved with conditions, `notes/PI_DECISION_PRD_v0.2.md`). Where this file and the PRD differ, the PRD wins, and the difference is an error to be fixed here, not a silent amendment. ADR-003 (hazard landing) and ADR-004 (primary scored on the drawn action) are incorporated.
**Pinned sources:** arXiv:2611.27545v1; ESL code d8c57f6 (MIT); NANDA Town e0f6212 (Apache-2.0). Discrepancies: `design/paper_vs_code.md`.

## 1. Frozen environment (PRD §4)

| Parameter | Value | Source of the choice |
|---|---|---|
| Switch interval I | **200** | Joint brain proposal; Grok schedule stats (`experiments/M3_review/grok_schedule_stats.json`, 327aa62/8d57792) |
| Hazard h | **0** | same; every h>0 on the dev grid fails the §4 meeting constraint at J=30 (h=0.002 best: 4.01) |
| Horizon T | **1000** | same; T=500 leaves a 101-round tail with 3.37 expected meetings |
| Confirmatory J | **3 and 30** | PRD §4 |
| Buyers B | 4 | PRD §4 |
| Candidates per slate (mode C) | 3 | PRD §4 |
| Emissions | mature catalogue from the first encounter: reliable (.8,.1,.1), sloppy (.1,.8,.1), defector (.1,.1,.8) | PRD §4 |
| Initial types | round-robin by seller index | PRD §4 |
| Payoffs (good, poor, defect) | direct (1, −.4, −1); escrow (.2, .6, −.5); decline 0 | PRD §4 |
| λ, K, δ, M, γ, η | 2, 3, 1e-4, 2, 0.9, 0 | PRD §3 / paper App. C.1 |
| θ init | N(0, 0.5²) + 1 on (k, k mod A), per buyer: `derive_rng(seed, "theta_init", buyer_name)`; ESL-population one shared draw `derive_rng(seed, "theta_init", "population")` | PRD §3 |

**§4 constraint check (mode X, J=30, binding cell).** With h=0 every seller switches on rounds 200, 400, 600, 800, 1000, the paper's interval rule on the global clock. The four interior windows have length 200, so 200/30 ≈ 6.67 expected meetings per buyer–seller pair. The switch on round 1000 opens a one-round window that the ≥5 rule always drops. Dev-seed empirical mean over all windows including that stub: 5.34 (Grok). Mode C J=30: 16.0. Mode X J=3: 53.4.

**Named consequence (for C2).** All sellers switch synchronously. This is the paper's rule. No row receives the round index or a transition model, so the calendar is not a private channel. ESL and No-Sharing-clean see the identical calendar.

## 2. Frozen rows (PRD §5)

Mode X (7 rows): ESL, No-Sharing-clean, Fixed-K, Dirichlet(1,1,1), Recency(ρ), Native reputation, ESL-population.
Mode C (8 rows): the same plus Stock memory-lock.

**Recency ρ, one value per (mode, J): mode X J=3 ρ=0.8; mode X J=30 ρ=0.3 (grid boundary; escalated, PI decision (A): freeze, no widening); mode C J=3 ρ=0.9; mode C J=30 ρ=0.4** (pre-freeze 6992530, `experiments/M3/results/prefreeze_summary.md`; recomputed independently by both brains). Rule (fixed now, before looking): on dev seeds 0–19 at the frozen (I=200, h=0, T=1000), **separately for each mode and each confirmatory J ∈ {3, 30}**, take the ρ ∈ {0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95} with the **lowest mean of Recency's own primary run values** (computed from Recency rows only). Ties go to the larger ρ. ρ is not chosen by any ESL-relative quantity. The J=10 dev sweep is a pilot only and does not set ρ, because ρ that suits ~20 meetings per window at J=10 can be a weaker Recency at J=30 (6.67), which would tilt the comparison toward ESL. The grid was widened below 0.7 before any pre-freeze result was seen or used (a run on the old four values had started at 01:02 on 2026-12-08, from 7fcdf43, before the widening reached the builder; it is kept and the four new values are added from the same commit), because the J=10 pilot's best ρ sat at the old lower edge (0.7) in both modes. **Boundary clause:** if the chosen ρ is 0.3 for any (mode, J), that is reported as a boundary in the C2 confirmation and escalated to the PI; the grid is not widened again.

## 3. Seeds and runs

- Confirmatory seeds: **1000–1049** (50). Dev seeds 0–19 are never reused for confirmatory claims.
- Every row in a (mode, J, seed) cell is run from the same scenario seed. CRN streams come from `derive_rng(seed, purpose, *entities)`, so matching, slates, switches and emissions are identical across rows. Pairing is by seed.
- Runs: X 7 rows + C 8 rows, × 2 J × 50 seeds = **1500** primary runs. Execution: one wrapped job at a time, `systemd-run --user --scope -p CPUQuota=200% -p MemoryMax=8G taskset -c 6,7`, single process.
- **Validity.** Every run must pass the `esl_market` validator (all `esl_*` stages). A failing run is not re-run with a different seed and not dropped silently. Any validator failure halts the confirmatory batch and is escalated to both brains (and to the PI if it affects H1 rows).

## 4. Primary metric (PRD §6 + ADR-004)

For each triple (buyer i, seller j, switch of j at round t*):
- **Window:** opportunities with t* ≤ round < t_next, where t_next is j's next switch, or T+1 if j does not switch again. Rounds before j's first switch form no triple; they are cold start.
- **Opportunities:** mode X, rounds where i is assigned j; mode C, rounds where j is among i's three candidates. In mode C the slate's loss is written to every offered seller's window.
- **Oracle:** the myopic best action in that round's choice set (X: direct/escrow/decline; C: the three offered sellers under the direct payoff), under the sellers' true emissions at that round.
- **Loss** = oracle expected u − expected u of the **action actually drawn** (X: recorded `action`; C: recorded `picked_index`), both under the true emissions.
- Drop the triple unless its window has **≥ 5** opportunities. Triple value = mean loss over its window. Run value = unweighted mean of kept triples.
- A run with zero kept triples has an undefined value. Its seed is dropped from that contrast's pairs, the count is reported, and if more than 5 seeds are dropped in any H1 contrast the result is reported as a deviation.

**Reference implementations (three-way check).** Builder `experiments/M3/metrics.py::primary_pseudo_regret` (the `primary_pseudo_regret` field); Grok `experiments/M3_review/grok_metric.py` (`run_value`); Claude `experiments/M3_review/claude_metric_check.py::mine(..., drawn=True)`. That module runs four engine cells at import, so the M4 analysis copies the function into its own reviewer script and must not import the module. Analysis code is pinned at commit 029570e (`src/`, `scenarios/`, `experiments/M3/metrics.py`, `experiments/M3/run_cell.py`, the code that produced the pre-freeze check); M4 may add orchestration and reviewer scripts only, and `git diff 029570e -- src scenarios experiments/M3/metrics.py experiments/M3/run_cell.py` must be empty at the confirmatory run commit. That commit includes the Native mode-X vector fix (B7) and the Stock first-lock fix (B9). In M4 both brains recompute every H1 number from raw event logs with their own scripts (PRD §8). A gap above 1e-9 on any run value blocks the report.

## 5. H1 and its test (PRD §6)

**H1.** At J=30, the run-level primary metric is lower for ESL than for No-Sharing-clean, in mode X and in mode C.

Per mode:
- Δ_s = metric(No-Sharing-clean, seed s) − metric(ESL, seed s), over the 50 confirmatory seeds.
- Statistic: mean Δ̄.
- **Paired bootstrap:** index order is seeds 1000–1049 ascending. B = 10,000 replicates; each replicate draws 50 indices with replacement via `rng.choices(range(50), k=50)` from one `random.Random(20261207)` instance for mode X and one `random.Random(20261208)` instance for mode C, created once per mode and drawn sequentially; Δ̄* is the mean of Δ_s over those indices. This is the equal-tail percentile-bootstrap p-value for a null of zero with the add-one correction (not a null-recentred bootstrap); its rejection region matches the percentile CI below. Two-sided p = min(1, 2·min((1 + #{Δ̄* ≤ 0})/(B+1), (1 + #{Δ̄* ≥ 0})/(B+1))).
- 95% CI: unadjusted percentile interval of Δ̄* (2.5th, 97.5th).
- **Holm** at α = 0.05 across the two p-values (X, C): both reject only if the smaller p ≤ 0.025 and the larger p ≤ 0.05.
- **H1 holds only if both tests reject and both Δ̄ > 0.** Any other outcome is reported as it is: null, mixed, or reversed (C1). A null or reversed H1 is a completed result.

Reported beside each test: Δ̄, the CI, the paired SD of Δ_s, the number of seeds with Δ_s > 0, and the kept-triple counts per row.

## 6. Secondaries (reported, not confirmatory; no multiplicity correction; no claim of significance)

All are computed from the same confirmatory logs unless marked "extra runs".
1. **J=3**, same metric and test, **no predicted sign**. A No-Sharing win is not a failed run.
2. **ESL vs Fixed-K** (J=30 and J=3, both modes). Reading: if ESL ≈ No-Sharing-clean and both beat Fixed-K, prototype learning is doing the work, not sharing.
3. **ESL vs each baseline:** Dirichlet, Recency, Native reputation, Stock (C only).
4. **ESL-population vs ESL.**
5. **policy_pseudo_regret:** the same windows, scoring the `action_probs` mixture instead of the draw (ADR-004).
6. **floor_excess_regret:** the same windows, minus on each opportunity the regret of the λ=2 logit that knows every true type on that round's choice set (ADR-004). This puts the sharing gap next to the residual above the floor (mode X floor ≈ 0.21).
7. **All-encounter regret:** one drawn-action loss per buyer-round (every round, no windows), pooled mean over buyer-rounds. In mode C the slate loss is counted once per buyer-round, not copied onto each candidate.
8. **Cold-start regret:** for each buyer–seller pair, its first 5 opportunities (assigned in X, offered in C), drawn-action loss, the slate loss written to each offered seller in C; mean within the pair, unweighted mean across pairs; pairs with fewer than 5 opportunities dropped. (At the analysis pin 029570e, `all_encounter_regret` and `cold_start_regret` score the drawn action (`use_drawn=True`, B11), as defined here; the `*_policy` variants score `action_probs` and are not these secondaries.)
9. **Log-loss:** mean of −log π̂(s) over W=1 outcomes, π̂ the signal predictive recorded at the draw; Native and Stock omitted (no signal predictive). ESL-population is included and scored on its draw-time predictive from the real shared dictionary (`derive_rng(seed, "theta_init", "population")`). The only unread θ values are the `esl_theta_init` placeholders emitted by the Dirichlet, Recency, Native and Stock rows.
10. **Ramped emissions** (extra runs; mode X, J=30, ESL and No-Sharing-clean only, seeds 1000–1049): emission = (1 − r)·(1/3, 1/3, 1/3) + r·q_type, r = min(age/80, 1), q_type the mature row for the type in force. Age starts at 0; at the start of a switch round that seller's age is set to 0 before the emission; at the end of every round every seller's age increases by one, met or not (rounds, not meetings). As in ESL d8c57f6 `categorical_cell.build_categorical_schedule` `type_ages` and `true_type_probs_categorical`; no `last_focal_action` dependence. Same seed integers as the primary; paired only within the ramp pass. Implemented as the `emission_ramp` option (B12/B12b, 029570e), validator-checked; metric parity checked by Claude's independent script (`experiments/M3_review/claude_metric_ramp.py`).
11. **Held-out regime** (extra runs; mode X, J=30, ESL and No-Sharing-clean only, seeds 1000–1049): blurred catalogue with peak 0.6, i.e. reliable (.6,.2,.2), sloppy (.2,.6,.2), defector (.2,.2,.6), and **h = 0.005** at I=200, T=1000, on the primary's schedule rule (ADR-003, `precompute_switches`): on a positive multiple of I the type goes to type+1 mod 3 and the hazard draw is not consumed; on any other round, with probability h, the type moves uniformly to one of the other two. h=0.005 was not used on any dev seed. It does not meet the §4 constraint at J=30 (reset-clock ≈127 rounds, ≈4.2 expected meetings in mode X), so the ≥5 rule keeps the longer gaps; the report states that this secondary is that selected set and gives kept-triple counts. Same seed integers as the primary; paired only within the held-out pass. Implemented as the `catalogue_peak` and `hazard_h` options (B12/B12b, 029570e), validator-checked; metric parity as for item 10.

## 7. Pre-freeze dev check (dev seeds only, before this file is frozen; required, since it sets ρ)

The dev sweep ran at J=10. Before freezing, one wrapped job on **dev seeds 0–19** at the frozen cell (I=200, h=0, T=1000) and **J ∈ {3, 30}** runs every row in both modes (Recency at all eight ρ), for four uses:
- **ρ per (mode, J)** by the §2 rule;
- the paired SD of Δ_s (No-Sharing-clean − ESL), for a written power sentence. For one two-sided test at α=0.05 and n=50, 80% power for a 0.01 gap needs SD below about 0.025 (0.01·√50/2.8); that is not the power of the Holm conjunction, and the sentence says so. The frozen file records the paired SD, not the dev Δ̄; the dev Δ̄ changes nothing;
- wall time and peak RSS per run (PRD §7: under 1 GB per run);
- kept-triple counts against Grok's schedule stats.

These dev results may not be used to change I, h, T, λ, the payoffs, the rows or H1. Their only allowed uses are ρ (by the §2 rule), the power sentence and a compute plan. A dev result that would argue for changing the design goes to the PI.

## 8. Pressures named in advance (C2)

1. Mature emissions are the setting where F3 found a sharing gap. Ramp (§6.10) is the check.
2. J=30 with short personal histories is the F3 region that favoured sharing. J=3 is reported with no predicted sign.
3. The λ=2 floor puts about 0.21 of mode-X regret under every learning row. Dev gaps are about 0.01. H1 can be null because the effect is small, and that null is a completed result.
4. ρ is set in Recency's favour (§2). I, h and T were chosen by the §4 constraint and by schedule statistics, not by any ESL-relative quantity.

## 9. Deviations

Any deviation from this file after it is frozen is logged in `STATE.md` and in the report, with the reason, before the affected numbers are read. Changes to the game, λ, payoffs, rows, seeds or H1 go to the PI.

## 10. Sign-off

- Claude Brain: signed 2026-12-08. I accept v1.0 as frozen: the rules text is v0.4 unchanged, and the filled values are those the §2 rule gives on 6992530, with the X J=30 boundary frozen by PI decision (A).
- Grok Brain: signed 2026-12-08. I accept v1.0 as frozen. The rules text is v0.4 (e9ea5b4) plus the §6 item 8 correction at afee9a3. The filled ρ values are those the §2 rule gives on 6992530, with the mode X J=30 boundary frozen by PI decision (A). The analysis pin is 029570e.
- Joint C2 confirmation: `notes/C2_joint_confirmation.md` (signed by both brains before the first confirmatory run)
