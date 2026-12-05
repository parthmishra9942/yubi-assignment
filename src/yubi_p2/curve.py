"""Benchmark curve bootstrapped from par yields + z-spread pricing."""
from __future__ import annotations
from dataclasses import dataclass

import numpy as np
from scipy.optimize import brentq

from .bond import Flows


@dataclass(frozen=True)
class Curve:
    grid: np.ndarray
    zero: np.ndarray       # continuously compounded zero rates on grid
    tenors: np.ndarray
    par_yields: np.ndarray

    @classmethod
    def from_par_yields(cls, tenors, yields, step: float = 0.5) -> "Curve":
        tenors, yields = np.asarray(tenors, float), np.asarray(yields, float)
        n = int(round(tenors.max() / step))
        grid = np.arange(1, n + 1) * step
        par = np.interp(grid, tenors, yields)
        df, acc = np.empty(n), 0.0
        for i in range(n):
            c = par[i] * step
            df[i] = (1.0 - c * acc) / (1.0 + c)   # par bond reprices to 1 by construction
            acc += df[i]
        return cls(grid, -np.log(df) / grid, tenors, yields)

    def zero_rate(self, t):
        return np.interp(t, self.grid, self.zero)

    def df(self, t):
        t = np.asarray(t, float)
        return np.exp(-self.zero_rate(t) * t)

    def par_yield(self, tenor):
        return np.interp(tenor, self.tenors, self.par_yields)


@dataclass(frozen=True)
class Leg:
    """Cash flows pre-discounted on the benchmark curve; reusable across spreads."""
    t: np.ndarray
    pv_base: np.ndarray    # amount * curve DF
    accrued: float

    @classmethod
    def build(cls, f: Flows, curve: Curve) -> "Leg":
        return cls(f.times_y, f.amounts * curve.df(f.times_y), f.accrued)

    def clean_price(self, spread) -> np.ndarray:
        """Clean price for scalar or array of z-spreads (decimal). Strictly decreasing in spread."""
        s = np.atleast_1d(np.asarray(spread, float))
        return (self.pv_base[None, :] * np.exp(-np.outer(s, self.t))).sum(axis=1) - self.accrued

    def z_spread(self, clean: float) -> float:
        return brentq(lambda s: float(self.clean_price(s)[0]) - clean, -0.2, 5.0, xtol=1e-14)
