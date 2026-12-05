# Problem 2 – Illiquid Asset Valuation & Uncertainty Calibration

**Submission Header:** Problem 2 – Illiquid Asset Valuation & Uncertainty Calibration

**Candidate Name:** Parth Mishra

**Institution & Roll Identifier:** VIT Bhopal University | 23BAI10539

**GitHub Repository Link:** https://github.com/parthmishra9942/yubi-assignment

**Target Commit Hash:** `6cd419ace2e1daa720daac93e22341173079b481` (code freeze; the only later commit writes this hash here)

## 1. Problem Definition
An illiquid bond has no reliable quote. The engine must return a price with an interval whose coverage is provable, and refuse to price when evidence is thin. The guarantee must hold for the *illiquid* bonds themselves, not just on average over a mostly liquid book.

## 2. Solution Approach with usecase
1. Analyst supplies a term sheet: rating, sector, maturity, coupon, frequency, day count, liquidity, issue size (`python -m yubi_p2.value ...`).
2. Engine builds the cash-flow schedule and discounts on a bootstrapped benchmark curve.
3. It predicts the z-spread, widens it to a 90% conformal interval calibrated inside the bond's liquidity bucket, and maps both to clean price.
4. Output: `PRICED` (price, interval, yield, duration, comparables, spread drivers) or `ABSTAIN` with a reason and no quote.

Trade-offs: modelling *spread over a curve* transfers across tenors and rate regimes. Ridge over boosted trees buys determinism and exact attribution at some accuracy cost.

## 3. User Interface Design
CLI: one bond in, JSON out; invalid input lists every error. `make run` writes a self-contained HTML report (valuations, coverage, shift study, calibration curve, abstain trade-off).

## 4. System Architecture & Technical Approach
Target y = log z-spread. Mean: ridge, λ by 5-fold CV (interior optimum). Scale σ(x): ridge on log|out-of-fold residual|. Score s = |y−μ|/σ, calibrated per liquidity bucket (Mondrian) with quantile rank ⌈(n+1)(1−α)⌉; if the rank exceeds n, or a bucket is empty, the interval is infinite and the engine abstains. Price is strictly decreasing in spread, so price coverage equals spread coverage exactly. Support gate: distance to the 5th nearest training bond versus the 99th percentile of leave-one-out distances. numpy/scipy only: vectorised, deterministic, auditable.

## 5. Invariants, Concurrency & Edge Conditions
47 tests (unit, Hypothesis property, regression):
- Exact `Fraction` parity to 1e-9; YTM and z-spread round-trip to 1e-9; curve reprices par instruments to 1e-12.
- Reported spread reproduces reported price; lo ≤ price ≤ hi; intervals nest across α; train/calibration/test disjoint.
- Finite-sample theorem checked: over 400 re-drawn splits, mean coverage per bucket lies in [1−α, 1−α+1/(n+1)].
- No priced output exceeds the width policy or leaves data support; abstentions never expose a price.
- Same seed gives byte-identical `report.json` across machines.

Edge cases: EOM and last-February 30/360, out-of-distribution bonds, α too small, empty calibration bucket, invalid term sheets. Concurrency: the fitted model is read-only, so valuations parallelise without locks.

## 6. Empirical Benchmarks & Performance Metrics
Seed 7; 8,000 synthetic bonds (4,000/2,000/2,000); Python 3.12, numpy 2.5.4, scipy 1.18.1; single core; liquidity-dependent Student-t(5) noise. Synthetic data only.

| 90% nominal | overall | illiquid / mid / liquid |
|---|---|---|
| Plain split conformal | 0.903 | **0.788** / 0.927 / 0.984 |
| Normalised | 0.899 | 0.874 / 0.892 / 0.934 |
| Normalised + Mondrian (ours) | 0.895 | 0.884 / 0.904 / 0.893 |

- Shift to 90% illiquid book: ours 0.898 → 0.885; plain 0.934 → 0.804.
- 25 unseen markets (n = 3,000–12,500): coverage 0.887–0.921 (mean 0.902); worst bucket 0.861.
- Price MAE 2.55 vs 3.41 for a rating×sector baseline.
- Abstain gate (4-pt width): 30% priced; MAE 0.49 priced vs 3.45 refused.
- Latency (laptop, machine dependent, `results/latency.json`): single valuation p50 0.1–0.4 ms; batch 7k–15k valuations/s.

## 7. Trade-Off Analysis & Scalability Limits
Mondrian costs ~0.2 pts of width for per-bucket guarantees that survive any liquidity-mix shift. Exchangeability within a bucket is assumed; regime change breaks it. Coverage on *accepted* bonds is empirical, since abstention conditions on width.
At 10×: (a) brute-force kNN is O(n) per query: use HNSW; (b) per-bond pricing loop: vectorise over padded cash-flow matrices; (c) drift: rolling per-bucket recalibration with a score-distribution alarm.

## 8. AI Assistance Audit Log
Tool: Claude (Anthropic), via Claude Code, for scaffolding, code, tests and review. Flaws found and fixed, each now pinned by a test:
1. **Unit error.** Generated valuation code exponentiated log-bps then multiplied by 1e4 again, so the report showed spreads like 2,349,035 bps. Diagnosed by rendering the report; fixed; a test requires the reported spread to reproduce the price.
2. **Wrong test expectation.** A generated test expected 33 days for 30/360 from 28-Feb to 31-Mar; the last-February rule gives 30. The engine was right; the test was corrected.
3. **Silent fallback.** An empty calibration bucket borrowed pooled scores, voiding the per-bucket guarantee. It now abstains.
4. **Over-claimed determinism.** CRLF and last-digit BLAS drift broke byte-identity across OSes; fixed with LF output and 10-significant-digit rounding.
