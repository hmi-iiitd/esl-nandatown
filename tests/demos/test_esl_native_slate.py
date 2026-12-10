# SPDX-License-Identifier: Apache-2.0
"""B2: slate order follows config, not lookup reputation sort."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from demos.esl_native.plugins import ESLNativeBuyer


class _FakeAPI:
    def __init__(self, lookup_order: list[str]):
        self._lookup_order = lookup_order

    def lookup(self, _cap: str):
        return [{"name": n} for n in self._lookup_order]


def test_slate_config_order_ignores_lookup_sort():
    buyer = ESLNativeBuyer.__new__(ESLNativeBuyer)
    buyer._sellers_cfg = ["seller-1", "seller-2", "seller-3", "seller-4"]
    buyer._sku = "widget"
    buyer.api = _FakeAPI(["seller-4", "seller-2", "seller-1", "seller-3"])
    slate, dropped = buyer._build_slate()
    assert slate == ["seller-1", "seller-2", "seller-3", "seller-4"]
    assert not dropped