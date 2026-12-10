# Claims box — ESL in NANDA Town

The text below is copied verbatim from `reports/M4_report.md` §5, which both brains signed (c2df433). Any README, doc, proposal or summary that states a result must use this box verbatim or link to it. It must keep the limits next to the win, and it must not describe ESL as a partner-selection or trust-default method.

Numbers (confirmatory seeds 1000–1049; Δ̄ = No-Sharing-clean − ESL post-switch pseudo-regret; positive means ESL is lower):

| Cell | Δ̄ | 95% CI | Seeds ESL lower |
|---|---|---|---|
| **J=30, mode X (H1)** | +0.0788 | [+0.0762, +0.0814] | 50/50 |
| **J=30, mode C (H1)** | +0.2442 | [+0.2396, +0.2487] | 50/50 |
| J=30 mode X, ramped emissions (secondary) | +0.0314 | [+0.0296, +0.0333] | 50/50 |
| J=30 mode X, held-out: blur 0.6 + hazard 0.005 (secondary) | −0.0034 | [−0.0042, −0.0025] | 8/50 |
| J=3, mode X (secondary, no predicted sign) | −0.0017 | [−0.0027, −0.0007] | 18/50 |
| J=3, mode C (secondary, no predicted sign) | −0.0055 | [−0.0111, −0.0003] | 25/50 |


- **Supported:** at J=30, ESL's post-switch regret is lower than No-Sharing-clean's. That ablation changes only dictionary scope. A mode-X window of 200 rounds expects about 6.7 meetings. The gap is larger in mode C (0.244) than in mode X (0.079). Mode C also changes the choice set and writes the slate loss onto every offered seller, so the difference is not a pure effect of partner choice. On the ramp, ESL stays ahead at about 40% of the mode-X primary gap (§4.9). A frozen shared dictionary does not produce the gain (§4.2).
- **Not supported:**
  - an ESL advantage at J=3. The point estimates are small and go the other way. That cell was not a confirmatory test;
  - a cold-start advantage against the per-partner rows at X J=30;
  - an advantage in the held-out regime. Blur and hazard were applied together (§4.10).
- **Design dependence, named in advance (PREREG §8, C2):** the primary cell has sharp (0.8) types and synchronous +1 switches, the region the F3 pilot flagged as favourable to sharing. The held-out result is the check on that, and it came out against ESL. Any claim about ESL in NANDA Town has to carry that qualifier.

