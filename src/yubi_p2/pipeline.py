"""End-to-end pipeline: market -> split -> fit -> valuations (shared by run.py and tests)."""
from __future__ import annotations
from dataclasses import dataclass

import numpy as np

from .model import SpreadValuer, design
from .synth import Market, make_market


@dataclass
class Split:
    tr: np.ndarray
    cal: np.ndarray
    te: np.ndarray


def features(m: Market, idx=None):
    s = np.arange(len(m)) if idx is None else idx
    return design(m.rating[s], m.sector[s], m.tenor[s], m.liq[s], m.size[s])


def target(m: Market, idx) -> np.ndarray:
    return np.log(m.spread[idx] * 1e4)      # log z-spread in bps


def make_split(n: int, seed: int) -> Split:
    p = np.random.default_rng(seed + 1).permutation(n)
    a, b = int(0.5 * n), int(0.75 * n)
    return Split(np.sort(p[:a]), np.sort(p[a:b]), np.sort(p[b:]))


def fit_valuer(m: Market, sp: Split, **kw) -> SpreadValuer:
    return SpreadValuer(**kw).fit(features(m, sp.tr), target(m, sp.tr), m.liq[sp.tr],
                                  features(m, sp.cal), target(m, sp.cal), m.liq[sp.cal])


def build(n: int = 8000, seed: int = 7):
    m = make_market(n, seed)
    sp = make_split(n, seed)
    return m, sp, fit_valuer(m, sp)
