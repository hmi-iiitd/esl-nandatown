# Epistemic Social Learning × NANDA Town

**How can AI agents make better decisions when the behaviour of other agents changes over time?**

[**Research preview v0.1.0**](https://github.com/hmi-iiitd/esl-nandatown/releases/tag/v0.1.0) · [ESL paper](https://arxiv.org/abs/2611.27545) · [NANDA Town](https://nandatown.projectnanda.org/) · [Experimental findings](reports/CLAIMS.md) · [Demonstrations](#see-the-demonstrations)

This repository integrates **Epistemic Social Learning (ESL)**, our NeurIPS 2026 research, with **NANDA Town**, an existing multi-agent interaction and evaluation platform. It contains a Python learning component, an external integration adapter, two working local demonstrations, and the evidence summaries from a preregistered evaluation.

The integration is an independent research extension, not an official NANDA Town release, a new peer-reviewed paper, or a proposal to replace Town's default trust, reputation or partner-selection mechanisms.

## Why does this matter?

Imagine an AI buyer choosing between several AI sellers. A seller that usually delivers a good service may become unreliable, while a previously unreliable seller may improve. Remembering past experiences with each seller is useful, but it can be slow to adapt when there are many sellers and encounters with any one seller are infrequent.

ESL explores a different approach: **learn recurring patterns of behaviour across interaction partners, and use those patterns to update beliefs about individual partners.** In this implementation, a buyer learns a common dictionary of behavioural patterns instead of learning a completely separate dictionary for every seller.

Integrating ESL into NANDA Town takes this idea beyond our original experimental setup. It offers a concrete way to study learning and adaptation alongside agent discovery, negotiation, transactions and interaction outcomes in an existing agent environment. The longer-term question is when this kind of learning might help agents operate in changing marketplaces.

## What we found

The preregistered evaluation included **1,700 simulation runs**: 1,500 primary runs across markets with 3 or 30 sellers, 100 runs with gradual changes in behaviour, and 100 held-out runs with less distinct seller types and unpredictable switching.

The primary comparison is with a carefully matched version of ESL that learns separate behavioural dictionaries for different partners (No-Sharing-clean). We measure how much expected utility is lost after sellers change type, relative to an idealised decision-maker that knows their current type. This is called *post-switch pseudo-regret*; lower is better.

In the primary 30-seller setting, where seller types are sharply distinguishable and change synchronously, sharing learned behavioural patterns helped in both modes. ESL had lower regret on all 50 confirmatory seeds in each mode.

| Experimental setting | Reduction in regret (baseline − ESL) | 95% confidence interval |
|---|---:|---:|
| 30 sellers, assigned matches (mode X) | +0.0788 | [0.0762, 0.0814] |
| 30 sellers, choice from a three-seller slate (mode C) | +0.2442 | [0.2396, 0.2487] |
| 30 sellers, gradual changes (secondary) | +0.0314 | [0.0296, 0.0333] |
| 30 sellers, blurred types and random switches (held out) | −0.0034 | [−0.0042, −0.0025] |
| 3 sellers, assigned matches (secondary) | −0.0017 | [−0.0027, −0.0007] |
| 3 sellers, slate (secondary) | −0.0055 | [−0.0111, −0.0003] |

Positive values favour ESL; negative values favour the no-sharing baseline. Only the first two rows are the primary hypothesis tests; the others are descriptive secondary results.

![Experimental results: comparison of post-switch regret with confidence intervals](reports/figures/claims_delta.svg)

**The interesting insight is not simply that sharing helps, but that it helps under particular conditions.** A frozen shared dictionary did not produce the gain. The benefit persisted, at reduced magnitude, when behaviour changed gradually. It did not extend to the three-seller settings or to the held-out setting with blurred types and random switches (where ESL was better on only 8 of 50 seeds). Nor was a cold-start advantage established over per-partner approaches in the primary assigned-matching setting; native reputation did particularly well at the beginning.

The larger gap in mode C should not be attributed solely to partner choice, because the mode also changes how observations and losses are assigned. The evaluation uses scripted sellers and learning buyers, not a population of independently learning real-world agents.

See the [authoritative claims and qualifiers](reports/CLAIMS.md), [full experimental report](reports/M4_report.md), [preregistration](preregistration/PREREG.md), and [limitations](reports/LIMITATIONS.md) for the precise scope of these results. The primary regime was identified as favourable to sharing before confirmation; the held-out reversal is an important boundary on the claim.

## See the demonstrations

There are two ways to see the integration in action, without running the larger evaluation. Both are local demonstrations using four sellers, not evidence of the 30-seller performance advantage.

### 1. Native Lab

ESL operates inside a Town scenario with buyer, seller and coordinator roles. Buyers select a partner, negotiate, pay for a direct trade, and update their beliefs after observing the delivery outcome. The demo does not exercise escrow.

[![Native Lab demonstration report](reports/screenshots/d2_lab.png)](reports/screenshots/d2_lab.png)

[View screenshot](reports/screenshots/d2_lab.png) · [HTML report](reports/demo/esl_native_seed0.html) · [Demo source](demos/esl_native/) · [Demo details](demos/esl_native/disclosure.md)

### 2. Separate-process demonstration

A buyer and four seller processes communicate through a Town coordinator on the same machine (localhost). This demonstrates the integration across process boundaries, rather than only in an in-process simulation. It is not a live public marketplace or a native Track stage-evaluator pass.

[![Separate-process demonstration report](reports/screenshots/d3_process.png)](reports/screenshots/d3_process.png)

[View screenshot](reports/screenshots/d3_process.png) · [HTML report](reports/demo/esl_process_seed0.html) · [Demo source](demos/esl_process/) · [Demo details](demos/esl_process/disclosure.md)

**To view the reports:** download the HTML files using GitHub's raw/download option, then open them in a browser. They are self-contained static reports, not hosted interactive services. No installation is needed to view the saved reports.

The demonstrations use seed 0 and a four-seller market. Sharing is off by default in this regime; the explicitly enabled comparison is labelled untested. The longer 300-round panels are illustrative only and are not confirmatory evidence.

## How the integration works

![Architecture of the ESL integration with NANDA Town](reports/figures/architecture.svg)

The Python ESL core is wrapped by a reusable deployment adapter, which exposes belief updates and buyer-side decision interfaces to the two demonstration tracks. The integration sits outside the Town core; no modification of NANDA Town's core is required.

Sharing is disabled by default unless the scenario asserts and validates the structure of the preregistered 30-seller regime. Overrides outside this regime are explicitly labelled as untested, rather than presented as established improvements.

## Try it locally

Python **3.12** was tested; 3.11 was not tested. Clone this repository and clone NANDA Town separately at commit `e0f62125057dbbcf87d4c07c34f458e0656ae480` (`nandatown==0.2.0`).

From the ESL integration checkout:

```bash
uv venv .venv --python 3.12
uv pip install -e /path/to/nandatown
uv pip install -e ".[dev,town]"
```

Start with the [minimal market example](examples/minimal_esl_market/) or follow the [demo instructions](docs/DEMO.md) and [adoption guide](docs/ADOPTION.md). The documented reproduction commands use a Linux resource wrapper from the original test environment; adapt the resource wrapper and paths to your own setup as appropriate.

## Evidence, reproducibility and transparency

The release includes the preregistration, aggregate and per-run metric CSVs, log hash manifests, recomputation scripts, committed demo traces, and prebuilt demo reports.

The raw event logs from the full 1,700-run evaluation and the full confirmatory runner are **not** distributed in v0.1.0. Consequently, the preview alone does not support complete independent rerunning or recomputation from those raw logs. The local demonstrations and their saved traces can be reproduced using the included instructions.

| Resource | Where to start |
|---|---|
| Scientific findings and boundaries | [Claims](reports/CLAIMS.md) · [Limitations](reports/LIMITATIONS.md) |
| Experimental design and results | [Preregistration](preregistration/PREREG.md) · [M4 report](reports/M4_report.md) |
| Recorded run-level metrics | [Primary CSV](experiments/M4/results/primary.csv) · [Gradual-change CSV](experiments/M4/results/ramp.csv) · [Held-out CSV](experiments/M4/results/heldout.csv) |
| Reproduction and evidence availability | [Reproduction guide](docs/REPRODUCE.md) |
| Integration details | [Technical overview](reports/TECHNICAL_REPORT.md) · [Integration notes](docs/INTEGRATION.md) · [Compatibility](reports/M5_compat_check.md) |
| Maintainer-facing material | [Integration proposal](docs/PROPOSAL.md) · [Roadmap](docs/ROADMAP.md) |
| Frozen release | [v0.1.0 archive and release notes](https://github.com/hmi-iiitd/esl-nandatown/releases/tag/v0.1.0) |

### AI-use disclosure

Development, the 1,700-run evaluation, the recomputation, and the release review were done by AI agents. Composer 2.5 wrote the code and ran the confirmatory jobs. Claude Opus 5.5 and Grok 4.7 recomputed and signed the results. Codex (`gpt-6.2-sol`) reviewed the release. No independent human evaluation was done. The PI is responsible for publication. See [AI_USE.md](AI_USE.md); the phrase “both brains” in the claims refers to these two AI agents. This expanded README was drafted with AI assistance as a post-release documentation update.

## Feedback and collaboration

We are grateful to the NANDA Town researchers for building the platform. We would welcome feedback from the maintainers and the wider community on the integration boundary, appropriate native interfaces, and experimental settings for studying adaptation in more complex agent environments.

In particular, the held-out and cold-start results raise useful research questions about when shared behavioural learning should be enabled and when simpler per-partner approaches may be preferable.

Please use the [repository issues](https://github.com/hmi-iiitd/esl-nandatown/issues) for technical questions or suggestions.

## Citation and licences

If you build on this work, please cite the [ESL paper](https://arxiv.org/abs/2611.27545) by Jainendra Shukla, Dhruv Jaiswal, Divyanshi Beniwal and Kiriti Kanjilal. Citation metadata is available in [CITATION.cff](CITATION.cff).

The integration is distributed under [Apache-2.0](LICENSE). The original [ESL reference implementation](https://github.com/jainendra2019/esl) is MIT-licensed; see [third-party notices](THIRD_PARTY_NOTICES.md). NANDA Town is a separate upstream project.

The v0.1.0 tag and release archive remain the frozen research preview. This README on the main branch expands the explanation of that same artifact.
