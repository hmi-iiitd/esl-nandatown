# esl_native disclosure (D2)

## Escrow layer (B1)

The ESL buyer path is **mode C**: a slate pick is a **direct** trade. Settlement uses `TownAPI.pay()` after negotiation. **`escrow_hold` / `escrow_release` are not used** on this path so we do not fake escrow coverage. Cold-start rounds **decline** (no purchase). The bundled `marketplace` scenario still demonstrates escrow separately.

## Partner slate (B2)

Each round: `lookup("sell.<sku>")` runs; the ESL slate is **configured sellers ∩ lookup names**, ordered by the YAML seller list. Lookup sort by `reputation.v1` is **not** used for ESL ranking. ESL never calls `api.reputation()` for choice.

## Prices and payment timing

All typed sellers share the same `ask_cents` / `floor_cents`. ESL picks the partner first; **only the picked seller is quoted** (the stock rule does not quote the whole slate). With flat asks, cold-start `fallback_partner` is the disclosed **name tie-break** (`min(seller name)` among the slate, or remembered preferred seller), traced as `stock_fallback_reason`.

`TownAPI.pay()` runs **after negotiation and before** the `delivery` message arrives, so funds settle **before** the delivery label (and ESL signal) is known. This is disclosed; the frozen ESL payoff table is not retuned.

## Ratings vs ESL signals

`rate()` collapses outcomes to Town’s **good** / **bad** (`reputation.v1`). ESL still observes signals **0, 1, 2** from labels full / partial / failed.

## Observation id (B3)

ESL `observe(..., outcome_id=order_id)` — one belief update per order.

## Rating collapse (B4)

Delivery label → `rate()` outcome: **full → good**, **partial → bad**, **failed → bad**. Failed deliveries still send a `delivery` message so the outcome is observed and rated.

## Seller types (B7, not M4)

Illustrative emission probabilities (not `TYPE_EMISSIONS` / M4 catalogue):

| Type | full | partial | failed |
|------|------|---------|--------|
| 0 | 0.7 | 0.2 | 0.1 |
| 1 | 0.2 | 0.6 | 0.2 |
| 2 | 0.1 | 0.2 | 0.7 |

Signals: full→0, partial→1, failed→2 (`esl_town.town.constants` SIGNAL_*). Emission RNG: `derive_rng(seed, "delivery", seller, round)`.

## Regime

J=4, T=120, synchronous type switch at round **60**. Not J=30; sharing **untested** is not an assertion.

## Event kinds

- **`esl_native_*`:** buyer ESL trace (every record carries the run’s `sharing_label`).
- **`typed_seller_switch`:** coordinator world event (not `esl_native_*`; no sharing label required).