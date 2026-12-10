# SPDX-License-Identifier: Apache-2.0
"""Sharing mode and regime assertion (structural validation only)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any

SHARING_LABEL_OFF = "sharing: off, reason: regime_not_asserted"
SHARING_LABEL_UNTESTED = (
    "sharing: on (untested regime: no evidence of benefit; see CLAIMS.md)"
)
SHARING_LABEL_ASSERTED = "sharing: on (asserted regime)"


class SharingMode(str, Enum):
    OFF = "off"
    ASSERTED = "asserted"
    UNTESTED = "untested"


@dataclass(frozen=True)
class RegimeAssertion:
    """Caller-supplied scenario facts; not detected online (A6)."""

    j: int
    switch_hazard: float
    switch_interval: int
    catalogue_peak: float
    sharp_types: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RegimeAssertion:
        return cls(
            j=int(data["j"]),
            switch_hazard=float(data["switch_hazard"]),
            switch_interval=int(data["switch_interval"]),
            catalogue_peak=float(data["catalogue_peak"]),
            sharp_types=bool(data.get("sharp_types", True)),
        )


def validate_regime(regime: RegimeAssertion) -> None:
    if regime.j != 30:
        raise ValueError("asserted regime requires J=30")
    if regime.switch_hazard != 0.0:
        raise ValueError("asserted regime requires synchronous switches (hazard 0)")
    if regime.switch_interval <= 0:
        raise ValueError("asserted regime requires positive switch_interval")
    if abs(regime.catalogue_peak - 0.8) > 1e-9:
        raise ValueError("asserted regime requires sharp catalogue peak 0.8")
    if not regime.sharp_types:
        raise ValueError("asserted regime requires sharp_types=True")


def sharing_label(mode: SharingMode) -> str:
    if mode is SharingMode.OFF:
        return SHARING_LABEL_OFF
    if mode is SharingMode.UNTESTED:
        return SHARING_LABEL_UNTESTED
    return SHARING_LABEL_ASSERTED


def resolve_sharing_at_construct(
    mode: SharingMode, regime: RegimeAssertion | None
) -> SharingMode:
    if mode is SharingMode.ASSERTED:
        if regime is None:
            raise ValueError("sharing=asserted requires a regime record")
        validate_regime(regime)
    return mode