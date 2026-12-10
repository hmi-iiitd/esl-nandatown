# SPDX-License-Identifier: Apache-2.0
"""Mailbox kinds for esl_process (not quote_request — no duplicate_delivery fault)."""

from __future__ import annotations

KIND_SLATE = "esl_slate"
KIND_SET_TYPE = "esl_set_type"
KIND_ORDER = "esl_order"
KIND_DELIVERY = "esl_delivery"
# World event (D2/D3 addendum): not an esl_native_* module record.
KIND_TYPED_SELLER_SWITCH = "typed_seller_switch"