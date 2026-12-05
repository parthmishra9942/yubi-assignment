"""Bond cash flows, accrued interest, yield <-> price, duration, convexity."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date

import numpy as np
from scipy.optimize import brentq

from .daycount import year_fraction
from .schedule import coupon_dates


@dataclass(frozen=True)
class Bond:
    maturity: date
    coupon: float          # annual rate, e.g. 0.07
    freq: int = 2
    daycount: str = "30/360"
    face: float = 100.0


@dataclass(frozen=True)
class Flows:
    times_y: np.ndarray    # ACT/365 years from settlement
    amounts: np.ndarray
    accrued: float
    remaining_frac: float  # fraction of current coupon period left (street convention)


def cashflows(bond: Bond, settle: date) -> Flows:
    prev, future = coupon_dates(bond.maturity, bond.freq, settle)
    nxt = future[0]
    elapsed = year_fraction(prev, settle, bond.daycount) / year_fraction(prev, nxt, bond.daycount)
    cpn = bond.face * bond.coupon / bond.freq
    amt = np.full(len(future), cpn)
    amt[-1] += bond.face
    t = np.array([(d - settle).days / 365.0 for d in future])
    return Flows(t, amt, cpn * elapsed, 1.0 - elapsed)


def _periods(f: Flows) -> np.ndarray:
    return f.remaining_frac + np.arange(len(f.amounts))


def dirty_from_yield(bond: Bond, f: Flows, y: float) -> float:
    v = 1.0 + y / bond.freq
    return float(np.sum(f.amounts * v ** (-_periods(f))))


def clean_from_yield(bond: Bond, settle: date, y: float) -> float:
    f = cashflows(bond, settle)
    return dirty_from_yield(bond, f, y) - f.accrued


def yield_from_clean(bond: Bond, settle: date, clean: float) -> float:
    f = cashflows(bond, settle)
    target = clean + f.accrued
    return brentq(lambda y: dirty_from_yield(bond, f, y) - target, -0.9, 10.0, xtol=1e-14, rtol=1e-14)


def modified_duration(bond: Bond, settle: date, y: float) -> float:
    f = cashflows(bond, settle)
    n, v = _periods(f), 1.0 + y / bond.freq
    p = np.sum(f.amounts * v ** (-n))
    return float(np.sum(f.amounts * n / bond.freq * v ** (-n - 1)) / p)


def convexity(bond: Bond, settle: date, y: float) -> float:
    f = cashflows(bond, settle)
    n, v = _periods(f), 1.0 + y / bond.freq
    p = np.sum(f.amounts * v ** (-n))
    return float(np.sum(f.amounts * n * (n + 1) / bond.freq**2 * v ** (-n - 2)) / p)
