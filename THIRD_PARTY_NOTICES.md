# Third-party notices

This repository's own code is licensed under the Apache License 2.0 (`LICENSE`), per PI decision 2026-12-07.

## ESL — Epistemic Social Learning (reference implementation)
- Source: https://github.com/jainendra2019/esl @ d8c57f65d98a4d52c01503efc658cde3f163559b (pinned).
- Paper: Shukla, Jaiswal, Beniwal, Kanjilal. *Epistemic Social Learning: Latent Behavioral Structure under Endogenous
  Multi-Agent Interaction.* NeurIPS 2026. arXiv:2611.27545v1 (pinned).
- Licence: MIT. Our ESL core is an independent re-expression of the paper's Eqs. (1)–(2) and Algorithm 1, tested for
  numerical parity against the reference code. Any file that copies or adapts ESL source must keep the notice below.

The ESL LICENSE file, reproduced verbatim:

```
ESL (Epistemic Social Learning) — licensing note
================================================

This software is shared for **research, education, and academic use**, and is
released under the permissive license below. You may also use it for other
purposes as permitted by that license.

The MIT License ( SPDX: MIT )
-----------------------------

Copyright (c) 2026 ESL contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## NANDA Town
- Source: https://github.com/projnanda/nandatown @ e0f62125057dbbcf87d4c07c34f458e0656ae480 (pinned). Licence: Apache-2.0.
  Used as an unmodified dependency; our plugins/roles/scenarios load through its public `plugin_files` mechanism.
