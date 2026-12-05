# Yubi Challenge: Problem 2, Illiquid Asset Valuation & Uncertainty Calibration

**Parth Mishra** · VIT Bhopal University · 23BAI10539 · write-up: [SUBMISSION.md](SUBMISSION.md) ·
report: [view rendered](https://htmlpreview.github.io/?https://github.com/parthmishra9942/yubi-assignment/blob/main/results/report.html) ([source](results/report.html))

| 90% coverage | worst liquidity bucket | 25 unseen markets | price MAE vs baseline | tests |
|---|---|---|---|---|
| 0.895 | 0.884 | 0.887–0.921 (mean 0.902) | 2.55 vs 3.41 pts | 47 passing |

Prices a thinly traded bond as a **point estimate with a calibrated 90% interval**, or **abstains with a reason**
when it cannot do so reliably. The interval's coverage is a finite-sample theorem (split conformal), held
**separately in every liquidity bucket** (Mondrian), so it survives any change in how illiquid the book is.

## Run

```bash
pip install -r requirements.lock      # Python 3.12; numpy/scipy only at runtime
make test                             # 47 unit / property / invariant / regression tests (~30 s)
make run                              # end-to-end (~10 s): results/report.html, report.json, latency.json
make robustness                       # 25 unseen markets (~2-3 min): results/robustness.json, refreshes the HTML
make value                            # value one bond from its term sheet (JSON)
```
Docker: `docker build -t yubi-p2 . && docker run --rm -v $PWD/results:/app/results yubi-p2`.
Windows without make: `set PYTHONPATH=src` then `python -m yubi_p2.run` (same for `pytest`, `yubi_p2.robustness`, `yubi_p2.value`).

## Value your own bond

```bash
python -m yubi_p2.value --rating A --sector Financials --maturity 2031-06-30 \
    --coupon 0.085 --liquidity 0.8 --issue-size 900 [--freq 2 --daycount 30/360 --alpha 0.1 --max-width 4]
```
`PRICED` returns clean/dirty price, the 90% interval in price, z-spread and yield, modified duration, convexity,
the three nearest comparable bonds and the **drivers** (each feature's exact multiplicative effect on the median
spread). `ABSTAIN` returns only the reason (`interval_too_wide`, `out_of_support`,
`calibration_set_too_small_for_alpha`) and an indicative mid that is labelled as not a quote. Invalid term sheets
are rejected with every problem listed at once.

## Execution flow

```
seeded market (curve, bonds, ratings, liquidity, heavy-tailed heteroscedastic spreads)
  -> bond core: schedule -> cash flows -> accrued -> curve-discounted legs
  -> split 50/25/25 (train / calibration / test, disjoint)
  -> ridge on log z-spread (lambda by 5-fold CV) + ridge scale model on out-of-fold residuals
  -> normalised, Mondrian (per liquidity bucket) split conformal -> [lo, hi] in spread space
  -> monotone map to clean price (price strictly decreasing in spread, so coverage carries over exactly)
  -> abstain gate: calibration set too small | out of data support | interval wider than policy
```

```
src/yubi_p2/  daycount, schedule, bond, curve   bond math (30/360 US, 30E/360, ACT/360, ACT/365F, ACT/ACT ISDA)
              synth, model, valuation           market generator, estimator + conformal + support gate, price-space valuation
              pipeline, run, report             orchestration, evaluation studies, self-contained HTML report
              value                             term-sheet CLI for a single bond
              robustness                        25-market generalisation study
tests/        test_bond_math, test_uncertainty_invariants, test_engine_extensions (+ conftest)
```

## What the report shows

Sample valuations (priced and refused), coverage by method and liquidity bucket, coverage as the book is shifted
towards illiquid bonds, an empirical check of the finite-sample conformal theorem, the calibration curve, the
abstain-gate trade-off, the 25-market study and latency.

`report.json` is byte-identical across runs **and machines** (floats rounded to 10 significant digits, LF line
endings, machine facts kept in `latency.json`). All data are synthetic; nothing here describes real Yubi data.
Dependencies are pinned in `pyproject.toml` and `requirements.lock`; the Docker base image is pinned to a patch version.
