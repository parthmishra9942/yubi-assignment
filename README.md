# Yubi Challenge: Problem 2, Illiquid Asset Valuation & Uncertainty Calibration

Prices a thinly traded bond as **point estimate + calibrated 90% interval**, or **abstains** when it cannot do so reliably.

## Run (one command, ~5 s)

```bash
make run            # or: docker build -t yubi-p2 . && docker run --rm -v $PWD/results:/app/results yubi-p2
make test           # 27 unit / property / invariant tests (~5 s)
```
Outputs: `results/report.html` (open in a browser), `results/report.json` (deterministic metrics), `results/latency.json` (timings, machine dependent).
Options: `python -m yubi_p2.run --n 8000 --seed 7`. Any seed gives a fresh market; nothing is hardcoded.

## Execution flow

```
seeded market (curve, bonds, ratings, liquidity, heavy-tailed realised spreads)
  -> bond core: schedule -> cash flows -> accrued -> curve-discounted legs
  -> split 50/25/25 (train / calibration / test, disjoint)
  -> ridge on log z-spread  +  ridge scale model on out-of-fold residuals
  -> normalised, Mondrian (per liquidity bucket) split conformal  -> [lo, hi] in spread space
  -> monotone map to clean price (price strictly decreasing in spread)
  -> abstain gate: interval too wide | out of data support | calibration set too small
```

```
src/yubi_p2/  daycount, schedule, bond, curve   exact bond math (30/360, 30E/360, ACT/360, ACT/365F, ACT/ACT)
              synth, model, valuation           market generator, estimator, price-space valuation + gate
              pipeline, run, report             orchestration, evaluation, HTML report
tests/        test_bond_math, test_uncertainty_invariants
```
Dependencies are pinned in `pyproject.toml` and `requirements.lock`; the Docker base image is pinned to a patch version.
