"""Spread model + split-conformal intervals + data-support gate (numpy only).

Target is log z-spread. Mean: ridge (lambda by deterministic 5-fold CV). Scale: ridge on
log|out-of-fold residual|. Conformal: normalised absolute-residual scores, optionally
Mondrian (calibrated separately per liquidity bucket) -> conditional coverage by bucket.
"""
from __future__ import annotations
from dataclasses import dataclass
from math import ceil

import numpy as np

LIQ_EDGES = (0.35, 0.65)
BUCKETS = ("illiquid", "mid", "liquid")
FEATURES = ("rating", "rating^2", "log_tenor", "rating*log_tenor", "illiquidity", "illiquidity*rating",
            "log_issue_size", "sector:Infrastructure", "sector:NBFC", "sector:RealEstate",
            "sector:Utilities", "sector:Manufacturing")


def design(rating, sector, tenor, liq, size) -> np.ndarray:
    r, lt, il = np.asarray(rating, float), np.log(np.asarray(tenor, float) / 5.0), 1.0 - np.asarray(liq, float)
    cols = [r, r**2, lt, r * lt, il, il * r, np.log(np.asarray(size, float)) - 5.5]
    cols += [(np.asarray(sector) == k).astype(float) for k in range(1, 6)]
    return np.column_stack(cols)


class Ridge:
    def fit(self, X, y, lam):
        self.mu, self.sd = X.mean(0), X.std(0) + 1e-12
        Z = (X - self.mu) / self.sd
        self.ym = y.mean()
        self.w = np.linalg.solve(Z.T @ Z + lam * len(y) * np.eye(Z.shape[1]), Z.T @ (y - self.ym))
        return self

    def predict(self, X):
        return ((X - self.mu) / self.sd) @ self.w + self.ym

    def contributions(self, X):
        """Exact additive decomposition: predict(X) == ym + contributions(X).sum(1)."""
        return ((X - self.mu) / self.sd) * self.w


def _cv_lambda(X, y, grid=(0.0, 1e-6, 1e-5, 1e-4, 1e-3, 1e-2, 1e-1, 1.0), k=5):
    fold = np.arange(len(y)) % k
    best = (np.inf, None, None)
    for lam in grid:
        oof = np.empty_like(y)
        for f in range(k):
            m = Ridge().fit(X[fold != f], y[fold != f], lam)
            oof[fold == f] = m.predict(X[fold == f])
        mse = float(np.mean((y - oof) ** 2))
        if mse < best[0]:
            best = (mse, lam, oof)
    return best[1], best[2]


def bucket(liq) -> np.ndarray:
    return np.digitize(np.asarray(liq, float), LIQ_EDGES)


def conformal_quantile(sorted_scores: np.ndarray, alpha: float) -> float:
    """Finite-sample-valid quantile: the ceil((n+1)(1-alpha))-th smallest score (inf if n too small)."""
    n = len(sorted_scores)
    k = ceil((n + 1) * (1.0 - alpha))
    return float("inf") if k > n else float(sorted_scores[k - 1])


@dataclass
class Prediction:
    mu: np.ndarray        # log median spread
    sigma: np.ndarray     # local scale
    q: np.ndarray         # conformal multiplier
    knn_dist: np.ndarray  # distance to k-th nearest training bond
    knn_idx: np.ndarray   # indices of nearest training bonds (k columns)

    @property
    def lo(self):
        return self.mu - self.q * self.sigma

    @property
    def hi(self):
        return self.mu + self.q * self.sigma


class SpreadValuer:
    def __init__(self, scale: bool = True, mondrian: bool = True, k: int = 5, support_q: float = 0.99):
        self.scale, self.mondrian, self.k, self.support_q = scale, mondrian, k, support_q

    def fit(self, X_tr, y_tr, liq_tr, X_cal, y_cal, liq_cal):
        self.lam, oof = _cv_lambda(X_tr, y_tr)
        self.mean = Ridge().fit(X_tr, y_tr, self.lam)
        if self.scale:
            self.scale_model = Ridge().fit(X_tr, np.log(np.abs(y_tr - oof) + 1e-3), 0.1)
        mu = self.mean.predict(X_cal)
        scores = np.abs(y_cal - mu) / self._sigma(X_cal)
        b = bucket(liq_cal) if self.mondrian else np.zeros(len(y_cal), int)
        nb = len(BUCKETS) if self.mondrian else 1
        # an empty bucket keeps an empty score set -> infinite quantile -> abstain (never a silent pooled fallback)
        self.scores = {i: np.sort(scores[b == i]) for i in range(nb)}
        # kNN support geometry
        self.zm, self.zs = X_tr.mean(0), X_tr.std(0) + 1e-12
        self.Z_tr = (X_tr - self.zm) / self.zs
        d, _ = self._knn(self.Z_tr, self.k + 1)
        self.d_max = float(np.quantile(d[:, -1], self.support_q))  # leave-one-out (col 0 is self)
        return self

    def _sigma(self, X):
        return np.exp(self.scale_model.predict(X)) if self.scale else np.ones(len(X))

    def _knn(self, Z, k, chunk=1024):
        D, I = [], []
        t2 = (self.Z_tr**2).sum(1)
        for s in range(0, len(Z), chunk):
            q = Z[s:s + chunk]
            d2 = (q**2).sum(1)[:, None] + t2[None, :] - 2.0 * q @ self.Z_tr.T
            idx = np.argpartition(d2, k - 1, axis=1)[:, :k]
            dk = np.take_along_axis(d2, idx, 1)
            o = np.argsort(dk, axis=1)
            D.append(np.sqrt(np.maximum(np.take_along_axis(dk, o, 1), 0)))
            I.append(np.take_along_axis(idx, o, 1))
        return np.vstack(D), np.vstack(I)

    def quantile_multiplier(self, liq, alpha: float) -> np.ndarray:
        b = bucket(liq) if self.mondrian else np.zeros(len(liq), int)
        cache = {i: conformal_quantile(self.scores.get(int(i), np.empty(0)), alpha) for i in np.unique(b)}
        return np.array([cache[i] for i in b])

    def predict(self, X, liq, alpha: float = 0.1) -> Prediction:
        d, idx = self._knn((X - self.zm) / self.zs, self.k)
        return Prediction(self.mean.predict(X), self._sigma(X), self.quantile_multiplier(liq, alpha), d[:, -1], idx)
