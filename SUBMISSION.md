# Problem 2 – Illiquid Asset Valuation & Uncertainty Calibration

**Candidate Name:** Parth Mishra

**Institution & Roll Identifier:** VIT Bhopal University | 23BAI10539

**GitHub Repository Link:** https://github.com/parthmishra9942/yubi-assignment

**Target Commit Hash:** `772e51abf9564791f6496a031f431fb16423b282` (code and results; later commits touch only SUBMISSION.md)

## 1. Problem Definition
An illiquid bond has no reliable quote. The engine must output a price with an interval whose coverage is provable, and refuse to price when the evidence is thin. "Provable" has to hold where it matters: for the *illiquid* bonds themselves, not just on average over a book dominated by liquid ones.

## 2. Solution Approach with usecase
1. An analyst supplies a term sheet: rating, sector, maturity, coupon, frequency, day count, liquidity score, issue size (`python -m yubi_p2.value ...`).
2. The engine builds the cash-flow schedule and prices off a bootstrapped benchmark curve.
3. It predicts the bond's z-spread, widens it to a 90% conformal interval calibrated within the bond's liquidity bucket, and maps both to clean prices.
4. Output: `PRICED` (price, interval, z-spread, yield, duration, convexity, three comparables, and the drivers of the spread) or `ABSTAIN` with a reason and no quote.

Trade-offs: modelling *spread over a curve* rather than price transfers across tenors and rate regimes. Ridge over boosted trees: determinism, auditability (exact additive attribution), minimal pinning; some accuracy cost.

## 3. User Interface Design (applicable: CLI + HTML report)
- **CLI** (`yubi_p2.value`): one bond in, JSON out. Invalid input is rejected with every problem listed. An abstention never carries a price field, only an `indicative_mid_not_a_quote` for audit.
- **Report** (`results/report.html`, self-contained, dark theme): headline KPIs; valuation cards with an interval bar, the realised price and driver chips; refusals shown as **NO QUOTE**; coverage by method and bucket; a covariate-shift chart; the finite-sample theorem check; calibration curve; abstain trade-off; the 25-market study; latency.

## 4. System Architecture & Technical Approach
Target y = log z-spread (bps). Mean: ridge, λ by deterministic 5-fold CV over {0, 1e-6, …, 1} (CV error is flat up to 1e-4; the chosen λ is interior, not a grid edge). Scale σ(x): ridge on log|out-of-fold residual|. Conformal score s = |y−μ|/σ, calibrated per liquidity bucket (Mondrian) with the finite-sample quantile ⌈(n+1)(1−α)⌉/n. If that rank exceeds n, or a bucket has no calibration data, the interval is infinite and the engine abstains; it never borrows another bucket's scores. Price is strictly decreasing in spread, so spread-space coverage equals price-space coverage exactly (tested). Support gate: distance to the 5th nearest training bond versus the 99th percentile of leave-one-out distances. Drivers: exp(wⱼ·zⱼ), the exact multiplicative effect of each feature on the median spread versus an average training bond (sums exactly, tested).
Bond core: EOM-aware schedules, five day counts, street-convention yield, brentq YTM, analytic duration and convexity.

## 5. Invariants, Concurrency & Edge Conditions
Invariants (47 tests incl. Hypothesis properties and regression tests):

- Float engine matches exact `Fraction` arithmetic to 1e-9; par bond prices to 100; YTM and z-spread round-trip to 1e-9.
- Bootstrapped curve reprices its par instruments to 1 within 1e-12. ACT/ACT ISDA is additive over any date triple; schedules are monotone and end at maturity.
- The reported z-spread is the spread that reproduces the reported price (to 1e-8).
- Intervals nest across α; lo ≤ price ≤ hi always; calibration/train/test are a disjoint partition.
- **Finite-sample theorem, checked**: re-drawing the calibration/test split 400 times, mean coverage in each bucket lies in [1−α, 1−α+1/(n+1)].
- Mondrian coverage stays in 0.86–0.94 for any illiquid share of the book; plain conformal falls below 0.85.
- No priced output exceeds the width policy or lies outside data support; a looser policy never accepts fewer bonds; an abstention never exposes a price.
- Same seed gives a byte-identical `report.json`, also across machines (floats rounded to 10 significant digits, LF endings; checked Linux vs Windows).

Adversarial cases: EOM maturities, last-day-of-February 30/360, 29-year CCC bond with an INR 2 cr issue (refused, out of support), α too small for the calibration set (refused), empty calibration bucket (refused), invalid term sheets (eight kinds, rejected), nested output paths. Concurrency: the engine is pure and stateless after fitting, so valuations parallelise without locks; the fitted model is read-only.

## 6. Empirical Benchmarks & Performance Metrics
Environment: seed 7, 8,000 synthetic bonds (4,000/2,000/2,000), Python 3.12, numpy 2.5.4, scipy 1.18.1, single core. Noise rises as liquidity falls, with Student-t(5) tails. **Results are on synthetic data and say nothing about real Yubi data.**

| 90% nominal | overall | illiquid / mid / liquid |
|---|---|---|
| A. Plain split conformal | 0.903 | **0.788** / 0.927 / 0.984 |
| B. Normalised only | 0.899 | 0.874 / 0.892 / 0.934 |
| C. Normalised + Mondrian (ours) | 0.895 | 0.884 / 0.904 / 0.893 |

At 95%: 0.952 overall, 0.954 illiquid. **Shift** (test book resampled to 10% → 90% illiquid): C 0.898 → 0.885, A 0.934 → 0.804. **Theorem check**: mean coverage 0.9010 / 0.9002 / 0.9018 against bands [0.9000, 0.9017] / [0.9000, 0.9012] / [0.9000, 0.9018], all inside Monte-Carlo error.
**25 unseen markets** (seeds 21–45, n = 3,000–12,500, `make robustness`): 90% coverage 0.887–0.921 (mean 0.902); illiquid bucket 0.863–0.955 (mean 0.904); worst bucket in any market 0.861; plain conformal on illiquid 0.748–0.844 (mean 0.789); accept rate 29–37%; MAE 0.45–0.56 accepted versus 3.25–3.91 abstained.
Price MAE 2.55 pts versus 3.41 for a rating×sector baseline (spread MAE 55 vs 79 bps). Abstain gate (4-pt width): 30% accepted, MAE 0.49 accepted versus 3.45 abstained, coverage on accepted 0.906.
Latency: see `results/latency.json` (machine dependent, deliberately kept out of `report.json`); on the development laptop a single valuation takes a few hundred µs and a batch runs several thousand valuations/s.

## 7. Trade-Off Analysis & Scalability Limits
Mondrian buckets cost a little width (10.9 vs 10.7 pts at 90%) in exchange for coverage that holds per bucket and therefore under any bucket-mix shift. The guarantee assumes exchangeability *within* a bucket; a regime change inside a bucket breaks it. Coverage *on accepted* bonds is empirical, not guaranteed, because abstention conditions on width. Intervals are honest but wide for illiquid high-yield names (median accept rate 33% at a 4-pt policy): the engine says so rather than inventing precision. Liquidity is a single synthetic score; a real deployment would build it from trade counts, quote dispersion and days since last trade.
At 10× scale: (a) brute-force kNN is O(n_train) per query: use an ANN index (HNSW); (b) the per-bond pricing loop bottlenecks batches: vectorise over padded cash-flow matrices; (c) drift: rolling or weighted recalibration per bucket, with an alarm on the score distribution.

## 8. AI Assistance Audit Log
Tool: an AI coding assistant, used for scaffolding, code, tests and review. Every item below was found by a test, a diagnostic or a review, and is pinned by a test.

1. **Wrong expectation, caught by a test.** An AI-written test asserted 33 days for 30/360 US from 28-Feb-2026 to 31-Mar-2026. The engine returned 30, and was right: the last-February rule sets d1=30, forcing d2 31→30. Test corrected.
2. **Marginal coverage hid a failure.** The initial plan used plain split conformal: 0.903 overall, but 0.788 on illiquid bonds. The design moved to normalised Mondrian calibration; a test pins the contrast.
3. **Fragile output path.** AI-written `run.py` crashed on a nested `--out` directory; fixed and tested.
4. **Dead code.** A generated `... if False else ...` expression was left in the pricing path; removed on review.
5. **Unit error shipped in the report.** Review of the rendered report found every card showing z-spreads like "2,349,035 bps": the model works in log-bps, but the AI-written valuation multiplied by 1e4 again. The same slip priced the "α too small" fallback at a 10,000× spread. Both fixed; a test now requires the reported spread to reproduce the reported price.
6. **Silent fallback broke the guarantee.** An empty calibration bucket fell back to pooled scores, giving an interval with no per-bucket guarantee. It now abstains (tested).
7. **Over-claimed determinism.** "Byte-identical report.json" held on one machine only: Windows wrote CRLF and BLAS differed in the last digits. Rounding to 10 significant digits with LF endings made Linux and Windows reports identical.
8. **Unreproducible claims.** Multi-market numbers in the write-up came from ad-hoc runs. They now come from `yubi_p2.robustness`, and every figure in Section 6 is regenerated by `make all`.
