# esl_process (D3) disclosure

D3 runs ESL learning over the **Town Track coordinator mailbox** on loopback (`127.0.0.1` only). It is **not** a Track stage-evaluator pass (`evaluator: esl-process-local`).

## Shared with D2

- Illustrative seller types and signal map: `demos/esl_native/types_table.py`, `demos/esl_native/disclosure.md`.
- D1 `PartnerSelector` from `esl_deploy` (unchanged).

## D3-specific

- **Driver joins as participant `market-1`** (E1). Admin credentials are used only for `/runs`, `GET /events`, and `/finish`.
- **No native reputation** (E6). There is no `rate()` and no `reputation_updated` tracing; native reputation is demonstrated in D2 Lab.
- **No admin-posted ESL facts** (E7). Replay uses the buyer `trace.jsonl`, cross-checked against coordinator `message_accepted` order.
- **Duplicate delivery** is exercised via persist-then-crash-then-lease redelivery (E2), not the `duplicate_delivery` fault (it targets `quote_request` only).
- **Type switches** are traced as `typed_seller_switch` world events in the buyer trace only; `PartnerSelector` is not notified of seller type changes (D1 replay reflects trace facts, not hidden switch state).