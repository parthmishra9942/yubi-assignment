"""Value ONE bond from its term sheet:  python -m yubi_p2.value --rating BBB --sector NBFC --maturity 2033-03-15 ...

Output is JSON. Status is PRICED (point, 90% interval, risk numbers, drivers, comparables) or
ABSTAIN (reason only, and an indicative mid that is explicitly not a quote).
"""
from __future__ import annotations
import argparse, json, sys
from dataclasses import dataclass
from datetime import date

import numpy as np

from .bond import Bond, cashflows, convexity, modified_duration, yield_from_clean
from .curve import Leg
from .daycount import CONVENTIONS
from .model import BUCKETS, FEATURES, bucket, design
from .pipeline import build
from .synth import RATINGS, SECTORS
from .valuation import DEFAULT_MAX_WIDTH, value_one


@dataclass(frozen=True)
class TermSheet:
    rating: str
    sector: str
    maturity: date
    coupon: float          # annual, decimal (0.0925 = 9.25%)
    liquidity: float       # 0 = never trades, 1 = trades daily
    issue_size_cr: float   # INR crore
    freq: int = 2
    daycount: str = "30/360"

    def validate(self, settle: date) -> None:
        errs = []
        if self.rating not in RATINGS:
            errs.append(f"rating must be one of {RATINGS}")
        if self.sector not in SECTORS:
            errs.append(f"sector must be one of {SECTORS}")
        if self.maturity <= settle:
            errs.append(f"maturity must be after settlement {settle.isoformat()}")
        if not 0.0 <= self.coupon < 1.0:
            errs.append("coupon must be a decimal in [0, 1), e.g. 0.0925")
        if not 0.0 <= self.liquidity <= 1.0:
            errs.append("liquidity must be in [0, 1]")
        if not self.issue_size_cr > 0:
            errs.append("issue size must be positive (INR crore)")
        if self.freq not in (1, 2, 4, 12):
            errs.append("freq must be 1, 2, 4 or 12")
        if self.daycount not in CONVENTIONS:
            errs.append(f"daycount must be one of {CONVENTIONS}")
        if errs:
            raise ValueError("; ".join(errs))


def _drivers(valuer, X, top: int = 4) -> list[dict]:
    """Exact multiplicative attribution of the median spread versus an average training bond."""
    c = valuer.mean.contributions(X)[0]
    order = np.argsort(-np.abs(c))[:top]
    return [{"feature": FEATURES[j], "spread_factor": round(float(np.exp(c[j])), 4)} for j in order]


def value_term_sheet(m, sp, valuer, ts: TermSheet, alpha: float = 0.1,
                     max_width: float = DEFAULT_MAX_WIDTH) -> dict:
    ts.validate(m.settle)
    tenor = (ts.maturity - m.settle).days / 365.25
    X = design(np.array([RATINGS.index(ts.rating)]), np.array([SECTORS.index(ts.sector)]), np.array([tenor]),
               np.array([ts.liquidity]), np.array([ts.issue_size_cr]))
    bond = Bond(ts.maturity, ts.coupon, ts.freq, ts.daycount)
    f = cashflows(bond, m.settle)
    leg = Leg.build(f, m.curve)
    pred = valuer.predict(X, np.array([ts.liquidity]), alpha)
    v = value_one(pred, 0, leg, valuer.d_max, max_width)
    out = {"settle": m.settle.isoformat(), "tenor_years": round(tenor, 4),
           "liquidity_bucket": BUCKETS[int(bucket([ts.liquidity])[0])],
           "coverage_target": 1 - alpha, "max_width_policy_pts": max_width,
           "support": {"knn_distance": round(float(pred.knn_dist[0]), 4), "limit": round(valuer.d_max, 4)}}
    if v.abstain:
        out |= {"status": "ABSTAIN", "reason": v.reason,
                "indicative_mid_not_a_quote": round(v.price, 4),
                "interval_width_pts": None if not np.isfinite(v.width) else round(v.width, 4)}
        return out
    ytm = lambda p: yield_from_clean(bond, m.settle, p)
    y_mid = ytm(v.price)
    out |= {"status": "PRICED", "clean_price": round(v.price, 4),
            "interval_clean": [round(v.lo, 4), round(v.hi, 4)], "interval_width_pts": round(v.width, 4),
            "accrued": round(f.accrued, 6), "dirty_price": round(v.price + f.accrued, 4),
            "z_spread_bps": {"mid": round(v.spread_bps, 2), "lo": round(float(np.exp(pred.lo[0])), 2),
                             "hi": round(float(np.exp(pred.hi[0])), 2)},
            "ytm": {"mid": round(y_mid, 6), "at_lo_price": round(ytm(v.lo), 6), "at_hi_price": round(ytm(v.hi), 6)},
            "modified_duration": round(modified_duration(bond, m.settle, y_mid), 4),
            "convexity": round(convexity(bond, m.settle, y_mid), 4),
            "drivers": _drivers(valuer, X),
            "comparables": [{"rating": RATINGS[m.rating[sp.tr[c]]], "sector": SECTORS[m.sector[sp.tr[c]]],
                             "tenor_years": round(float(m.tenor[sp.tr[c]]), 2),
                             "liquidity": round(float(m.liq[sp.tr[c]]), 3),
                             "z_spread_bps": round(float(m.spread[sp.tr[c]] * 1e4), 1)} for c in v.comparables]}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Value one illiquid bond from its term sheet (JSON to stdout).")
    ap.add_argument("--rating", required=True, choices=RATINGS)
    ap.add_argument("--sector", required=True, choices=SECTORS)
    ap.add_argument("--maturity", required=True, type=date.fromisoformat, help="YYYY-MM-DD")
    ap.add_argument("--coupon", required=True, type=float, help="annual coupon as decimal, e.g. 0.0925")
    ap.add_argument("--liquidity", required=True, type=float, help="0 (never trades) .. 1 (trades daily)")
    ap.add_argument("--issue-size", required=True, type=float, help="issue size, INR crore")
    ap.add_argument("--freq", type=int, default=2, choices=[1, 2, 4, 12])
    ap.add_argument("--daycount", default="30/360", choices=CONVENTIONS)
    ap.add_argument("--alpha", type=float, default=0.1, help="miscoverage; 0.1 -> 90%% interval")
    ap.add_argument("--max-width", type=float, default=DEFAULT_MAX_WIDTH, help="abstain if interval wider (pts)")
    ap.add_argument("--n", type=int, default=8000)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args(argv)
    if not 0 < a.alpha < 1:
        ap.error("alpha must be in (0, 1)")
    ts = TermSheet(a.rating, a.sector, a.maturity, a.coupon, a.liquidity, a.issue_size, a.freq, a.daycount)
    m, sp, valuer = build(a.n, a.seed)
    try:
        res = value_term_sheet(m, sp, valuer, ts, a.alpha, a.max_width)
    except ValueError as e:
        ap.error(str(e))
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
