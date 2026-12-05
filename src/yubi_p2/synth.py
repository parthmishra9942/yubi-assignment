"""Seeded synthetic credit market. No fixed answers: every number derives from the RNG seed.

Realised 'fair' spreads are heteroscedastic (noise grows as liquidity falls) with heavy
(Student-t, df=5) tails, so the uncertainty layer must earn its coverage.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np

from .bond import Bond, cashflows
from .curve import Curve, Leg

RATINGS = ["AAA", "AA", "A", "BBB", "BB", "B", "CCC"]
SECTORS = ["Financials", "Infrastructure", "NBFC", "RealEstate", "Utilities", "Manufacturing"]
BASE_BPS = np.array([55, 85, 130, 210, 380, 620, 1150.0])
SECTOR_MULT = np.array([1.0, 0.92, 1.08, 1.15, 0.95, 1.2])
SETTLE = date(2026, 6, 30)


@dataclass
class Market:
    curve: Curve
    settle: date
    bonds: list[Bond]
    rating: np.ndarray
    sector: np.ndarray
    tenor: np.ndarray
    liq: np.ndarray
    size: np.ndarray        # issue size, INR crore
    spread: np.ndarray      # realised fair z-spread (decimal)
    legs: list[Leg]

    def __len__(self):
        return len(self.bonds)

    def true_price(self, i: int) -> float:
        return float(self.legs[i].clean_price(self.spread[i])[0])


def make_curve(rng: np.random.Generator) -> Curve:
    tenors = np.array([0.5, 1, 2, 3, 5, 7, 10, 20, 30.0])
    level = rng.uniform(0.055, 0.075)
    slope = rng.uniform(0.002, 0.012)
    y = level + slope * (1 - np.exp(-tenors / 6.0)) + rng.normal(0, 0.0005, tenors.size)
    return Curve.from_par_yields(tenors, y)


def make_market(n: int, seed: int, settle: date = SETTLE) -> Market:
    rng = np.random.default_rng(seed)
    curve = make_curve(rng)
    rating = rng.choice(7, n, p=[.08, .14, .22, .26, .16, .10, .04])
    sector = rng.integers(0, len(SECTORS), n)
    tenor = rng.uniform(0.75, 15.0, n)
    ln_size = rng.normal(5.5, 1.0, n)
    liq = 1.0 / (1.0 + np.exp(-(0.9 * (ln_size - 5.5) + 0.7 * rng.normal(size=n))))
    il = 1.0 - liq
    mu = (np.log(BASE_BPS[rating]) + 0.25 * np.log(tenor / 5.0)
          + np.log(SECTOR_MULT[sector]) + 0.35 * il)
    sd = 0.04 + 0.30 * il**1.5 + 0.01 * rating
    eps = rng.standard_t(5, n) / np.sqrt(5.0 / 3.0)
    spread = np.exp(mu + sd * eps) / 1e4
    bonds, legs = [], []
    for i in range(n):
        mat = settle + timedelta(days=int(tenor[i] * 365.25))
        cpn = max(0.01, round((float(curve.par_yield(tenor[i])) + np.exp(mu[i]) / 1e4) * 400) / 400)
        b = Bond(mat, cpn, int(rng.choice([1, 2], p=[.2, .8])), str(rng.choice(["30/360", "ACT/ACT"])))
        bonds.append(b)
        legs.append(Leg.build(cashflows(b, settle), curve))
    return Market(curve, settle, bonds, rating, sector, tenor, liq, np.exp(ln_size), spread, legs)
