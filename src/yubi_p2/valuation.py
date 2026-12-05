"""Turn spread-space predictions into price-space valuations with an abstain gate."""
from __future__ import annotations
from dataclasses import dataclass, field

import numpy as np

from .curve import Leg

DEFAULT_MAX_WIDTH = 4.0   # price points; policy knob (risk appetite), not a fitted parameter


@dataclass
class Valuation:
    price: float
    lo: float
    hi: float
    spread_bps: float
    abstain: bool
    reason: str
    comparables: list[int] = field(default_factory=list)

    @property
    def width(self) -> float:
        return self.hi - self.lo


def value_one(pred, i: int, leg: Leg, d_max: float, max_width: float = DEFAULT_MAX_WIDTH) -> Valuation:
    # pred.* live in log(bps): exp() gives bps directly; /1e4 converts bps -> decimal for pricing
    s_lo, s_mid, s_hi = np.exp(pred.lo[i]), np.exp(pred.mu[i]), np.exp(pred.hi[i])
    if not np.isfinite(pred.q[i]):
        return Valuation(float(leg.clean_price(s_mid / 1e4)[0]), float("nan"), float("nan"),
                         float(s_mid), True, "calibration_set_too_small_for_alpha")
    # price is strictly decreasing in spread, so the high-spread bound is the LOW price bound
    p_hi, p_mid, p_lo = leg.clean_price(np.array([s_lo, s_mid, s_hi]) / 1e4)
    reason = ""
    if pred.knn_dist[i] > d_max:
        reason = "out_of_support"
    elif p_hi - p_lo > max_width:
        reason = "interval_too_wide"
    return Valuation(float(p_mid), float(p_lo), float(p_hi), float(s_mid), bool(reason), reason,
                     [int(j) for j in pred.knn_idx[i][:3]])
