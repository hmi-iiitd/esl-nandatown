# M4 report: Epistemic Social Learning (ESL) in NANDA Town, confirmatory results

**Status:** Signed by both brains, 2026-12-08 (Claude draft be0163c; Grok amendments d910605, accepted by Claude).
**Rules:** `preregistration/PREREG.md` v1.0 (frozen; both brains signed, a60110a) and `notes/C2_joint_confirmation.md` (both brains signed). **Runs:** builder 45ebb91. 1,700 runs passed every `esl_*` validator stage, from code 111d2ee; the diff on the pinned paths against analysis pin 029570e is empty. **Independent recomputation:** Claude `experiments/M4_review/claude_h1.py` (59db6c3, 1010dc9); Grok `experiments/M4_review/grok_h1.py` (0df071f; outputs acf0b7b, b6f3ddb, 2cf0b0b). Both read the raw event logs. Every run value matches the builder's CSV: Claude's maximum gap is 5.6e-17, and Grok's are all within 1e-9. Grok checked each log's sha256 against the CSV column.

## 1. Result in one paragraph

H1 holds. In the 30-seller market, ESL's post-switch pseudo-regret is lower than No-Sharing-clean's in both modes:
- mode X (exogenous matching): by 0.079;
- mode C (three-candidate slate): by 0.244.

ESL is lower on all 50 confirmatory seeds in each mode, and the Holm-corrected bootstrap test rejects in both. No-Sharing-clean differs from ESL only in dictionary scope (PRD §5, ADR-002). Whether the gain requires that dictionary to be learned is the Fixed-K comparison in §4.2.

The advantage is not universal, and the report states where it fails:
- **3 sellers:** No-Sharing-clean is slightly lower than ESL (−0.002 in X, −0.005 in C).
- **Held-out pass (blurred catalogue, random hazard switches):** No-Sharing-clean is slightly lower (−0.003).
- **Cold start (each pair's first five encounters):** in mode X at J=30, ESL is worse than every per-partner row on all 50 seeds. That does not hold for every row in every cell (§4.7).

## 2. Setting (frozen; PREREG §1–§3)

- **Market:** NANDA Town Lab scenario `esl_market`. 4 ESL-type buyers and J sellers.
- **Seller types:** three types written from one catalogue: reliable (.8,.1,.1), sloppy (.1,.8,.1) and defector (.1,.1,.8).
- **Switching:** every seller switches synchronously, +1 mod 3, every I=200 rounds, with h=0 and T=1000.
- **Decisions:** λ=2 logit draw. The payoffs are direct (1, −.4, −1), escrow (.2, .6, −.5) and decline 0.
- **Learner:** ESL as in arXiv:2611.27545v1 and the code at d8c57f6: K=3, M=2, γ=0.9, η=0, Eqs. (1)–(2). The validator replays every update and every draw.
- **Rows:**
  - ESL;
  - No-Sharing-clean (the same init, buffer and divisor, with the gradient routed per partner);
  - Fixed-K (ESL's own init, frozen);
  - Dirichlet(1,1,1);
  - Recency, with ρ set per (mode, J) on dev seeds by Recency's own metric: 0.8 / 0.3 / 0.9 / 0.4 for X3 / X30 / C3 / C30. The X30 value is the grid boundary, frozen by PI decision (A);
  - Native reputation;
  - Stock memory-lock (mode C only);
  - ESL-population (four buyers sharing one dictionary).
- **Seeds:** confirmatory seeds 1000–1049. The dev seeds 0–19 were never reused.
- **Primary metric (ADR-004):** for each (buyer, seller, switch) window with at least 5 opportunities, the mean over the window of oracle expected utility minus the expected utility of the action actually drawn. The run value is the unweighted mean of windows.

## 3. H1 (confirmatory; PREREG §5)

Δ_s = metric(No-Sharing-clean) − metric(ESL) per seed. The test is a paired bootstrap with B=10,000, using the preregistered RNG seeds. Holm is applied across the two modes.

| J=30 | Δ̄ | 95% CI | p (two-sided) | paired SD | seeds Δ>0 | kept triples / run |
|---|---|---|---|---|---|---|
| mode X | **+0.0788** | [+0.0762, +0.0814] | 2/10001 | 0.0094 | 50/50 | 384.3 |
| mode C | **+0.2442** | [+0.2396, +0.2487] | 2/10001 | 0.0165 | 50/50 | 480.0 |

Both p ≤ 0.025 and both Δ̄ > 0, so **H1 holds.** No seed was dropped and no run had zero kept triples.

Size and scale:
- The mode-X λ=2 floor is about 0.21. On the floor-excess regret (§4), ESL sits 0.073 above the floor and No-Sharing-clean 0.151 above it, so sharing removes about half of the excess.
- In mode C the excess falls from 0.348 to 0.104.
- PREREG §8 had warned that the dev gaps of about 0.01 came from shorter intervals and were not an estimate for this cell. The confirmatory gaps are much larger.

## 4. Secondaries (descriptive; no multiplicity correction; no significance claims; PREREG §6)

Sources: `experiments/M4_review/claude_secondaries.txt` (9e38472). Values are means over 50 seeds. Differences are paired, with percentile bootstrap intervals.

**4.1 J=3, no predicted sign.**
- Mode X: Δ̄ = −0.0017 [−0.0027, −0.0007], with 18/50 seeds positive.
- Mode C: Δ̄ = −0.0055 [−0.0111, −0.0003], with 25/50 seeds positive.
- Both brains recomputed these values.
- The point estimates favor No-Sharing-clean by a small amount. J=3 was pre-registered with no predicted sign, and these intervals are not a confirmatory test. The direction agrees with the F3 pilot's J=3 post-switch result, which included zero.

**4.2 Sharing vs learning (ESL vs Fixed-K).**
- Fixed-K, ESL's initial dictionary frozen, is worse than ESL in every setting: by +0.084 in X30, +0.277 in C30, +0.069 in X3 and +0.259 in C3, on 50/50 seeds each.
- At J=30, Fixed-K's mean is also above No-Sharing-clean, by +0.005 in mode X (47/50 seeds) and +0.033 in mode C (50/50). The large gap is Fixed-K against ESL. A frozen shared dictionary does not produce ESL's J=30 gain.

**4.3 ESL vs each baseline, J=30 primary.** Row − ESL, with ESL lower on 50/50 seeds in every case:

| Row | Mode X | Mode C |
|---|---|---|
| Dirichlet | +0.086 | +0.282 |
| Recency | +0.055 | +0.178 |
| Native reputation | +0.116 | +0.159 |
| Stock memory-lock | — | +0.275 |

At J=3, ESL is also lower than Dirichlet, Recency, Native and Stock, on 49–50/50 seeds.

**4.4 ESL-population vs ESL.** ESL-population (one dictionary shared by the four buyers) is lower than per-buyer ESL in every setting: −0.018 in X30, −0.041 in C30, −0.034 in X3 and −0.100 in C3.

**4.5 Policy and floor-excess regret.** The policy regret scores the λ=2 mixture instead of the draw. The floor-excess regret subtracts the known-type λ=2 logit. The No-Sharing-clean minus ESL sign agrees with the primary in every (mode, J). At J=30 the policy differences differ from the primary by under 0.001, and the floor-excess differences match the primary.

**4.6 All-encounter regret** (every drawn decision, including cold start and pre-switch rounds). ESL is lower than No-Sharing-clean at J=30: +0.056 in X and +0.173 in C, on 50/50 seeds. At J=3, No-Sharing-clean is lower: −0.004 in X and −0.0105 in C.

**4.7 Cold-start regret** (each buyer–seller pair's first 5 opportunities).
- At X30, ESL is worse than No-Sharing-clean (−0.022), Fixed-K, Dirichlet (−0.029), Recency and Native (−0.069), on 0/50 seeds in each of those contrasts. In C30 the gap against Native is −0.227, also 0/50.
- Native reputation has the lowest cold-start mean in all four cells.
- The deficit is not uniform. At C30, Stock is only −0.008 and ESL is lower on 21/50 seeds. At C3, Fixed-K is −0.006 and ESL is lower on 2/50 seeds. ESL-population's cold-start regret is higher than ESL's in every cell, so ESL is not worse than every row.
- The X30 deficit against the per-partner rows is on every seed. The report does not treat a story about unseparated initial prototypes as a measured result. The all-encounter mean at J=30 still favors ESL (§4.6), so the post-switch gain outweighs this early deficit in that average.

**4.8 Log-loss** (predictive at the draw; Native and Stock have no predictive). ESL's predictive is better than No-Sharing-clean, Fixed-K, Dirichlet and Recency at J=30, on 50/50 seeds each. At J=3, No-Sharing-clean is slightly better in both modes, and Recency is better in mode X. In mode C, Recency's difference is −0.0009 and ESL is lower on 28/50 seeds.

**4.9 Ramp pass** (mode X, J=30; emissions mature over 80 rounds after each switch, as in ESL's own headline schedule). ESL keeps its advantage: Δ̄ = +0.0314 [+0.0296, +0.0333], 50/50 seeds. That is about 40% of the primary gap. Both brains recomputed this value.

**4.10 Held-out pass** (mode X, J=30; blurred catalogue with peak 0.6, plus hazard switches at h=0.005 under ADR-003; neither was used on any dev seed).
- **Result:** reversed and small. Δ̄ = −0.0034 [−0.0042, −0.0025], with 8/50 seeds positive. Both brains recomputed it.
- **Kept triples:** 320.4 per run. The ≥5 rule selects among the hazard-shortened windows, as PREREG §6.11 states.
- **Both regrets fall.** ESL goes from 0.281 to 0.199 and No-Sharing-clean from 0.360 to 0.196. The reversal is No-Sharing-clean improving by more, not ESL getting worse.
- **What drives it** (Grok's analysis of the logs, `notes/grok_heldout_read.md`, bdb34f2):
  - It is not the shorter windows: windows of 150 rounds or more still give −0.0036.
  - It appears both in windows started by the scheduled interval (−0.0017) and in those started by a hazard switch (−0.0068).
  - It persists when the same actions are scored on the sharp catalogue (−0.006).
- **What the logs cannot say:** blur and hazard were applied together, so the logs cannot attribute the reversal to one of them.
- **Conclusion:** the J=30 sharing advantage found under sharp, synchronous types does not carry over to this blurred, asynchronous regime.

## 5. How to read this

- **Supported:** at J=30, ESL's post-switch regret is lower than No-Sharing-clean's. That ablation changes only dictionary scope. A mode-X window of 200 rounds expects about 6.7 meetings. The gap is larger in mode C (0.244) than in mode X (0.079). Mode C also changes the choice set and writes the slate loss onto every offered seller, so the difference is not a pure effect of partner choice. On the ramp, ESL stays ahead at about 40% of the mode-X primary gap (§4.9). A frozen shared dictionary does not produce the gain (§4.2).
- **Not supported:**
  - an ESL advantage at J=3. The point estimates are small and go the other way. That cell was not a confirmatory test;
  - a cold-start advantage against the per-partner rows at X J=30;
  - an advantage in the held-out regime. Blur and hazard were applied together (§4.10).
- **Design dependence, named in advance (PREREG §8, C2):** the primary cell has sharp (0.8) types and synchronous +1 switches, the region the F3 pilot flagged as favourable to sharing. The held-out result is the check on that, and it came out against ESL. Any claim about ESL in NANDA Town has to carry that qualifier.

## 6. Fidelity limits

- The ESL core implements arXiv:2611.27545v1 Eqs. (1)–(2) and Algorithm 1 as in the reported code path (`categorical_cell` / `ablation_a3` at d8c57f6). M1 parity is ≤1e-8. Paper-vs-code differences are listed in `design/paper_vs_code.md` (11 items).
- **Our extensions, not the paper's:**
  - partner choice (mode C);
  - the NANDA Town market;
  - the No-Sharing-clean ablation (ADR-002, which differs from the paper's No-Sharing; paper_vs_code §4);
  - the drawn-action windowed primary (ADR-004; not the paper's PSR window, §7);
  - synchronous mature-type sellers in the primary (§6).
- The constant step size is outside Theorem 1 (paper §5), as in the paper's own headline.
- Opponents are scripted sellers. Only buyers learn (paper_vs_code §8).

## 7. Deviations

None from PREREG v1.0.
- ρ at X30 sits on the grid boundary, which was disclosed and frozen by the PI before any confirmatory run.
- The harness needed one correction before any confirmatory run (incremental CSV and an all-stage halt; 740f83a → 88c6a75).
- The runs recorded code SHA 111d2ee, which differs from the accepted harness 88c6a75 only in STATE.md.

## 8. Reproduction

```
systemd-run --user --scope -p CPUQuota=200% -p MemoryMax=8G taskset -c 6,7 .venv/bin/python experiments/M4/confirm.py --pass primary --out experiments/M4/results/primary.csv
# then --pass ramp, --pass heldout; logs in runs/M4/<pass>/ (sha256 in experiments/M4/results/<pass>_logs.sha256)
# review commands used the same systemd-run / taskset wrapper as the confirmatory runs
.venv/bin/python experiments/M4_review/claude_h1.py primary   # and ramp, heldout
.venv/bin/python experiments/M4_review/claude_secondaries.py
```
Wall time was about 2.4 h on 2 cores, and the logs take 3.3 GB.

## Signatures

- Claude Brain: signed 2026-12-08. I accept this text, including Grok's amendments (d910605), and every number in it matches my independent outputs.
- Grok Brain: signed 2026-12-08. I accept this text. H1 holds on the recomputed logs, and the secondary figures match the builder CSV.
