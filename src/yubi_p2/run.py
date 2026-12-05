"""One-command pipeline: python -m yubi_p2.run  ->  results/report.{json,html} + results/latency.json"""
from __future__ import annotations
import argparse, json, platform, time
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import scipy

from .bond import Bond, cashflows
from .curve import Leg
from .model import BUCKETS, bucket, conformal_quantile
from .pipeline import build, features, fit_valuer, target
from .report import write_html
from .synth import RATINGS, SECTORS, Market
from .valuation import DEFAULT_MAX_WIDTH, value_one
from .value import _drivers

ALPHAS = (0.2, 0.1, 0.05)


def _cov(valuer, m, sp, idx, alpha):
    X, y = features(m, idx), target(m, idx)
    p = valuer.predict(X, m.liq[idx], alpha)
    hit = (y >= p.lo) & (y <= p.hi)
    width = np.array([m.legs[i].clean_price(np.exp(p.lo[j]) / 1e4)[0] - m.legs[i].clean_price(np.exp(p.hi[j]) / 1e4)[0]
                      for j, i in enumerate(idx)]) if np.all(np.isfinite(p.q)) else np.array([np.nan])
    return hit, float(np.nanmean(width))


def coverage_table(m, sp, methods):
    te = sp.te
    ill = te[m.liq[te] < 0.35]
    out = {}
    for name, v in methods.items():
        row = {}
        for a in ALPHAS:
            hit, w = _cov(v, m, sp, te, a)
            hi_ill, _ = _cov(v, m, sp, ill, a)
            b = bucket(m.liq[te])
            row[str(a)] = {"nominal": 1 - a, "overall": float(hit.mean()), "avg_price_width": w,
                           "illiquid_shift": float(hi_ill.mean()), "n_illiquid": int(len(ill)),
                           "by_bucket": {k: float(hit[b == i].mean()) for i, k in enumerate(["illiquid", "mid", "liquid"])}}
        out[name] = row
    return out


def calibration_curve(valuer, m, sp):
    grid = np.linspace(0.02, 0.5, 25)
    X, y = features(m, sp.te), target(m, sp.te)
    return [{"nominal": float(1 - a), "empirical": float(np.mean((lambda p: (y >= p.lo) & (y <= p.hi))(valuer.predict(X, m.liq[sp.te], a))))} for a in grid]


def point_metrics(m, sp, valuer):
    te = sp.te
    p = valuer.predict(features(m, te), m.liq[te], 0.1)
    est = np.array([m.legs[i].clean_price(np.exp(p.mu[j]) / 1e4)[0] for j, i in enumerate(te)])
    tru = np.array([m.true_price(i) for i in te])
    # baseline: mean log-spread by (rating, sector) on train
    tr = sp.tr
    key = lambda idx: m.rating[idx] * 10 + m.sector[idx]
    tab = {k: target(m, tr[key(tr) == k]).mean() for k in np.unique(key(tr))}
    glob = target(m, tr).mean()
    base = np.array([m.legs[i].clean_price(np.exp(tab.get(key(np.array([i]))[0], glob)) / 1e4)[0] for i in te])
    sb = np.exp(target(m, te))
    return {"model_price_MAE": float(np.abs(est - tru).mean()), "baseline_rating_sector_MAE": float(np.abs(base - tru).mean()),
            "model_spread_MAE_bps": float(np.abs(np.exp(p.mu) - sb).mean()),
            "baseline_spread_MAE_bps": float(np.abs(np.exp([tab.get(k, glob) for k in key(te)]) - sb).mean())}


def abstain_study(m, sp, valuer):
    te = sp.te
    p = valuer.predict(features(m, te), m.liq[te], 0.1)
    y = target(m, te)
    hit = (y >= p.lo) & (y <= p.hi)
    out = []
    for w in (1.0, 2.0, DEFAULT_MAX_WIDTH, 8.0, 1e9):
        vals = [value_one(p, j, m.legs[i], valuer.d_max, w) for j, i in enumerate(te)]
        acc = np.array([not v.abstain for v in vals])
        err = np.array([abs(v.price - m.true_price(i)) for v, i in zip(vals, te)])
        out.append({"max_width": w if w < 1e8 else "none", "accept_rate": float(acc.mean()),
                    "coverage_on_accepted": float(hit[acc].mean()) if acc.any() else None,
                    "MAE_accepted": float(err[acc].mean()) if acc.any() else None,
                    "MAE_abstained": float(err[~acc].mean()) if (~acc).any() else None})
    return out


def shift_study(m, sp, methods, alpha=0.1, mixes=(0.1, 0.3, 0.6, 0.9), reps=200):
    """Covariate shift in the liquidity mix: resample the test set so a share `mix` is illiquid.
    Mondrian coverage holds per bucket, so it must survive ANY reweighting of buckets; pooled methods need not."""
    te = sp.te
    X, y, b = features(m, te), target(m, te), bucket(m.liq[te])
    hits = {k: (lambda p: (y >= p.lo) & (y <= p.hi))(v.predict(X, m.liq[te], alpha)) for k, v in methods.items()}
    rng = np.random.default_rng(10_007)
    pools = [np.flatnonzero(b == i) for i in range(len(BUCKETS))]
    base = np.array([len(pools[1]), len(pools[2])], float) / (len(pools[1]) + len(pools[2]))
    out = []
    for mix in mixes:
        w = np.array([mix, *(1 - mix) * base])
        cov = {k: [] for k in methods}
        for _ in range(reps):
            cnt = rng.multinomial(len(te), w)
            idx = np.concatenate([rng.choice(pools[i], c, replace=True) for i, c in enumerate(cnt)])
            for k in methods:
                cov[k].append(hits[k][idx].mean())
        out.append({"illiquid_share": mix, **{k: float(np.mean(v)) for k, v in cov.items()}})
    return out


def exchangeability_check(valuer, m, sp, alpha=0.1, reps=400):
    """Empirical check of the finite-sample theorem. Mean and scale are fitted on TRAIN only, so calibration and
    test scores are exchangeable; re-drawing the cal/test split many times, mean coverage in every bucket must lie
    in [1 - alpha, 1 - alpha + 1/(n_cal + 1)] (up to Monte-Carlo error)."""
    pool = np.concatenate([sp.cal, sp.te])
    X, y = features(m, pool), target(m, pool)
    s = np.abs(y - valuer.mean.predict(X)) / valuer._sigma(X)
    b = bucket(m.liq[pool])
    rng = np.random.default_rng(20_011)
    out = []
    for i, name in enumerate(BUCKETS):
        si = s[b == i]
        n_cal = len(si) // 2
        cov = []
        for _ in range(reps):
            perm = rng.permutation(len(si))
            q = conformal_quantile(np.sort(si[perm[:n_cal]]), alpha)
            cov.append(np.mean(si[perm[n_cal:]] <= q))
        cov = np.array(cov)
        out.append({"bucket": name, "n_cal": int(n_cal), "mean_coverage": float(cov.mean()),
                    "mc_std_err": float(cov.std(ddof=1) / np.sqrt(reps)),
                    "theory_lo": 1 - alpha, "theory_hi": 1 - alpha + 1 / (n_cal + 1)})
    return out


def latency(m, sp, valuer, reps=2000):
    te = sp.te
    X, L = features(m, te), m.liq[te]
    ts = []
    for r in range(reps):
        j = r % len(te)
        t0 = time.perf_counter()
        p = valuer.predict(X[j:j + 1], L[j:j + 1], 0.1)
        value_one(p, 0, m.legs[te[j]], valuer.d_max)
        ts.append((time.perf_counter() - t0) * 1e6)
    t0 = time.perf_counter()
    p = valuer.predict(X, L, 0.1)
    for j, i in enumerate(te):
        value_one(p, j, m.legs[i], valuer.d_max)
    dt = time.perf_counter() - t0
    return {"single_us_p50": float(np.percentile(ts, 50)), "single_us_p95": float(np.percentile(ts, 95)),
            "single_us_p99": float(np.percentile(ts, 99)), "batch_n": int(len(te)), "batch_per_sec": float(len(te) / dt)}


def showcase(m, sp, valuer):
    """Three illustrative valuations incl. an out-of-distribution bond."""
    from .model import design
    te = sp.te
    p = valuer.predict(features(m, te), m.liq[te], 0.1)
    vals = [value_one(p, j, m.legs[i], valuer.d_max) for j, i in enumerate(te)]
    pick = lambda cond: next((j for j, v in enumerate(vals) if cond(v, te[j])), 0)
    js = [pick(lambda v, i: not v.abstain and m.liq[i] > 0.7 and m.rating[i] == 3),
          pick(lambda v, i: not v.abstain and m.liq[i] < 0.3 and m.rating[i] >= 4),
          pick(lambda v, i: v.abstain and v.reason == "interval_too_wide")]
    cards = []
    for j in js:
        i = te[j]; v = vals[j]
        cards.append({"label": f"{RATINGS[m.rating[i]]} {SECTORS[m.sector[i]]} {m.tenor[i]:.1f}y, liquidity {m.liq[i]:.2f}",
                      "coupon": m.bonds[i].coupon, "price": v.price, "lo": v.lo, "hi": v.hi, "spread_bps": v.spread_bps,
                      "abstain": v.abstain, "reason": v.reason, "true_price": m.true_price(i),
                      "drivers": _drivers(valuer, features(m, np.array([i]))),
                      "comparables": [f"{RATINGS[m.rating[sp.tr[c]]]} {SECTORS[m.sector[sp.tr[c]]]} {m.tenor[sp.tr[c]]:.1f}y @ {m.spread[sp.tr[c]]*1e4:.0f}bps" for c in v.comparables]})
    # out-of-distribution: 29y CCC with a tiny issue size
    b = Bond(m.settle + timedelta(days=int(29 * 365.25)), 0.16, 2, "30/360")
    leg = Leg.build(cashflows(b, m.settle), m.curve)
    X = design(np.array([6]), np.array([3]), np.array([29.0]), np.array([0.02]), np.array([2.0]))
    po = valuer.predict(X, np.array([0.02]), 0.1)
    v = value_one(po, 0, leg, valuer.d_max)
    cards.append({"label": "CCC RealEstate 29.0y, liquidity 0.02, issue size INR 2 cr (out of distribution)", "coupon": 0.16,
                  "price": v.price, "lo": v.lo, "hi": v.hi, "spread_bps": v.spread_bps, "abstain": v.abstain,
                  "reason": v.reason, "true_price": None, "drivers": _drivers(valuer, X), "comparables": []})
    return cards


def _stable(o, sig=10):
    """Round floats to `sig` significant digits: last-ulp BLAS differences across CPUs/OSes vanish,
    so report.json is byte-identical across machines, not just across runs."""
    if isinstance(o, float):
        return o if not np.isfinite(o) else float(f"{o:.{sig}g}")
    if isinstance(o, dict):
        return {k: _stable(v, sig) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_stable(v, sig) for v in o]
    return o


def write_json(obj, path):
    path.write_text(json.dumps(_stable(obj), indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=8000)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="results")
    a = ap.parse_args(argv)
    t0 = time.time()
    m, sp, valuer = build(a.n, a.seed)
    methods = {"A_plain_split_conformal": fit_valuer(m, sp, scale=False, mondrian=False),
               "B_normalised": fit_valuer(m, sp, scale=True, mondrian=False),
               "C_normalised_mondrian": valuer}
    rep = {"env": {"seed": a.seed, "n_bonds": a.n, "split": [len(sp.tr), len(sp.cal), len(sp.te)],
                   "numpy": np.__version__, "scipy": scipy.__version__,
                   "settle": m.settle.isoformat(), "ridge_lambda": valuer.lam, "support_dist_max": valuer.d_max},
           "point": point_metrics(m, sp, valuer), "coverage": coverage_table(m, sp, methods),
           "calibration_curve": calibration_curve(valuer, m, sp), "abstain": abstain_study(m, sp, valuer),
           "showcase": showcase(m, sp, valuer), "shift": shift_study(m, sp, methods),
           "exchangeability": exchangeability_check(valuer, m, sp)}
    lat = latency(m, sp, valuer) | {"python": platform.python_version(), "platform": platform.platform(terse=True)}
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    write_json(rep, out / "report.json")
    write_json(lat, out / "latency.json")   # timing kept apart: non-deterministic
    rob = out / "robustness.json"
    write_html(_stable(rep), lat, out / "report.html", json.loads(rob.read_text()) if rob.exists() else None)
    c = rep["coverage"]["C_normalised_mondrian"]["0.1"]
    print(f"done in {time.time() - t0:.1f}s | 90% coverage overall {c['overall']:.3f}, illiquid bucket {c['by_bucket']['illiquid']:.3f} | "
          f"price MAE {rep['point']['model_price_MAE']:.3f} vs baseline {rep['point']['baseline_rating_sector_MAE']:.3f} | "
          f"p99 {lat['single_us_p99']:.0f}us, {lat['batch_per_sec']:.0f}/s")


if __name__ == "__main__":
    main()
