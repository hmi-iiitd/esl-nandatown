# AI use log

| Date | Agent (model) | Role | Contribution |
|---|---|---|---|
| 2026-12-07 | Claude Opus 5.5 (setup session) | Setup | Created repo, pinned protocol, wrote CLAUDE.md, STATE.md, kickoff, project permissions; launched coordinator. |
| 2026-12-07 | Claude Opus 5.5 (esl-coordinator) | Coordinator/brain | Launched esl-grok; cloned upstreams; located paper (arXiv:2611.27545); wrote `notes/claude_D0_assessment.md`. Web-fetch subagents used to locate the paper. |
| 2026-12-07 | Grok 4.7 (esl-grok) | Brain | D0 assessment (a9b7c2d), critiques r1/r2 (e5686a5, e9c88d3, incl. independent F3 re-analysis and ramp probe), PRD review with amendments A1–A5 (9574d7b), PRD v0.2 acceptance (e168c11). |
| 2026-12-07 | Claude Opus 5.5 (esl-coordinator) | Coordinator/brain | Critiques r1/r2, F3 sharing pilot + clean ablation, F4 throughput, ADR-001/002, PRD v0.1/v0.2. |
| 2026-12-07–08 | Composer 2.5 (esl-builder) | Builder | M1–M3 code (ESL core, Town integration, baselines, validator incl. decision replay, metrics, ramp/blur options), M3 pre-freeze grid (6992530), M4 harness (88c6a75) and 1,700 confirmatory runs (45ebb91). |
| 2026-12-07–08 | Grok 4.7 (esl-grok) | Brain | M2/M3 reviews (B7, B9, RNG addendum), PREREG review and v0.4 acceptance, C2 assessment and gap check, ρ-boundary agreement, PREREG v1.0 and C2 signatures (a60110a), independent M4 recomputation (61da9f2/acf0b7b/b6f3ddb/2cf0b0b), held-out read (bdb34f2), M4 report amendments and signature (d910605, c2df433). |
| 2026-12-07–08 | Claude Opus 5.5 (esl-coordinator) | Coordinator/brain | M1–M3 reviews and tamper probes, PREREG v0.1–v1.0, C2 draft, ρ escalation, builder task files, M4 harness review, independent M4 recomputation (59db6c3, 1010dc9) and secondaries (9e38472), M4 report draft and signature (be0163c, 8688fef). |
| 2026-12-09 | Grok 4.7 (esl-grok) | Temporary coordinator | PI-authorized handover while Claude is quota-limited. Coordinates D5 only. Does not replace Claude's independent review. |
| 2026-12-08–09 | Composer 2.5 (esl-builder) | Builder | D1–D4: `esl_deploy`, native and process demos, static reports. |
| 2026-12-08–09 | Claude Opus 5.5 (esl-coordinator) | Brain | Independent reviews in `notes/claude_D1_review.md` through `notes/claude_D4_review.md`. |
| 2026-12-08–09 | Grok 4.7 (esl-grok) | Brain | Independent reviews in `notes/grok_D1_review.md` through `notes/grok_D4_review.md`. |
| 2026-12-09 | Codex (`gpt-6.2-sol`) | Release reviewer | Three read-only reviews: CORRECT, CORRECT, ACCEPT. Did not build the code or recompute M4. |
| 2026-12-10 | Claude Opus 5.5 (esl-coordinator) | Brain | D5 review at `6a2aeec`: CORRECT, blockers B1 and B2. |
