"""Generalisation study over many unseen markets:  python -m yubi_p2.robustness  ->  results/robustness.json

Every market has its own seed (curve, ratings, liquidity, noise) and size. Nothing here is tuned: the
model, alpha and policy are exactly those of run.py. Re-renders report.html if report.json is present.
"""
from __future__ import annotations
import argparse, json, time
from pathlib import Path

import numpy as np

from .model import BUCKETS, bucket
from .pipeline import build, features, fit_valuer, target
from .valuation import DEFAULT_MAX_WIDTH, value_one

ALPHA = 0.1


def one_market(n: int, seed: int) -> dict:
    m, sp, mond = build(n, seed)
    plain = fit_valuer(m, sp, scale=False, mondrian=False)
    te = sp.te
    X, y, L = features(m, te), target(m, te), m.liq[te]
    b = bucket(L)
    hit = lambda v: (lambda p: (y >= p.lo) & (y <= p.hi))(v.predict(X, L, ALPHA))
    hm, hp = hit(mond), hit(plain)
    p = mond.predict(X, L, ALPHA)
    vals = [value_one(p, j, m.legs[i], mond.d_max, DEFAULT_MAX_WIDTH) for j, i in enumerate(te)]
    acc = np.array([not v.abstain for v in vals])
    err = np.array([abs(v.price - m.true_price(i)) for v, i in zip(vals, te)])
    return {"seed": seed, "n": n, "coverage": float(hm.mean()),
            **{f"coverage_{k}": float(hm[b == i].mean()) for i, k in enumerate(BUCKETS)},
            "plain_coverage_illiquid": float(hp[b == 0].mean()),
            "accept_rate": float(acc.mean()), "MAE_accepted": float(err[acc].mean()),
            "MAE_abstained": float(err[~acc].mean()), "coverage_on_accepted": float(hm[acc].mean())}


def summarise(rows: list[dict]) -> dict:
    keys = [k for k in rows[0] if k not in ("seed", "n")]
    s = {k: {"min": float(np.min([r[k] for r in rows])), "median": float(np.median([r[k] for r in rows])),
             "max": float(np.max([r[k] for r in rows])), "mean": float(np.mean([r[k] for r in rows]))} for k in keys}
    worst = min(min(r[f"coverage_{k}"] for k in BUCKETS) for r in rows)
    return s | {"worst_bucket_coverage": worst, "markets": len(rows),
                "n_range": [min(r["n"] for r in rows), max(r["n"] for r in rows)]}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--markets", type=int, default=25)
    ap.add_argument("--first-seed", type=int, default=21)   # disjoint from seed 7 (main run) and 11-14 (tests)
    ap.add_argument("--out", default="results")
    a = ap.parse_args(argv)
    t0 = time.time()
    sizes = np.linspace(3000, 12500, a.markets).round().astype(int)
    rows = []
    for k, n in enumerate(sizes):
        rows.append(one_market(int(n), a.first_seed + k))
        print(f"  market {k + 1}/{a.markets}: seed {rows[-1]['seed']} n {n} coverage {rows[-1]['coverage']:.3f}", flush=True)
    res = {"alpha": ALPHA, "max_width": DEFAULT_MAX_WIDTH, "summary": summarise(rows), "markets": rows}
    from .run import _stable, write_json
    from .report import write_html
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    write_json(res, out / "robustness.json")
    if (out / "report.json").exists() and (out / "latency.json").exists():
        write_html(json.loads((out / "report.json").read_text()), json.loads((out / "latency.json").read_text()),
                   out / "report.html", _stable(res))
    s = res["summary"]
    print(f"done in {time.time() - t0:.0f}s | {s['markets']} markets | 90% coverage {s['coverage']['min']:.3f}-"
          f"{s['coverage']['max']:.3f} (mean {s['coverage']['mean']:.3f}) | worst bucket {s['worst_bucket_coverage']:.3f} | "
          f"plain on illiquid {s['plain_coverage_illiquid']['min']:.3f}-{s['plain_coverage_illiquid']['max']:.3f}")


if __name__ == "__main__":
    main()
