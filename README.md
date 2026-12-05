# 🔥 Illiquid Bond Valuation & Uncertainty Calibration

> **Yubi Challenge · Problem 2** — a price, a *provable* interval, or a reasoned refusal.

[![CI](https://github.com/parthmishra9942/yubi-assignment/actions/workflows/ci.yml/badge.svg)](https://github.com/parthmishra9942/yubi-assignment/actions/workflows/ci.yml)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-e5383b?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![Tests](https://img.shields.io/badge/Tests-47%20passing-e5383b?style=for-the-badge&logo=pytest&logoColor=white)](#-verification)
[![Coverage](https://img.shields.io/badge/90%25%20Coverage-0.895-18181b?style=for-the-badge)](#-results)
[![Deps](https://img.shields.io/badge/Runtime%20deps-numpy%20%2B%20scipy-18181b?style=for-the-badge&logo=numpy&logoColor=white)](requirements.lock)
[![Deterministic](https://img.shields.io/badge/Output-byte--identical-18181b?style=for-the-badge)](#-verification)

<p align="center">
  <img src="assets/demo.gif" alt="Project walkthrough: pipeline, live CLI demo, results and report" width="100%" style="border-radius: 10px;">
</p>

<p align="center">
  <b>Parth Mishra</b> · VIT Bhopal University · 23BAI10539<br>
  📄 <a href="SUBMISSION.md">Write-up</a> ·
  📊 <a href="https://htmlpreview.github.io/?https://github.com/parthmishra9942/yubi-assignment/blob/main/results/report.html">Live report</a> ·
  🧾 <a href="results/report.html">Report source</a>
</p>

---

## 💡 The idea in 30 seconds

An illiquid bond has no reliable quote. This engine predicts its **z-spread** over a bootstrapped benchmark curve,
wraps it in a **90% conformal interval**, and maps both to clean prices. It **refuses to quote** when the evidence
is thin.

The twist: plain conformal prediction is only right *on average*. On a book dominated by liquid bonds it reports
0.903 coverage while covering just **0.788 of the illiquid bonds**, the very bonds this engine exists for.
Calibrating **separately inside each liquidity bucket** (Mondrian conformal) fixes that. The guarantee then holds
for *any* liquidity mix.

## 📈 Results

| 🎯 Metric (held-out data, 90% nominal) | Value |
|---|---|
| Coverage, overall | **0.895** |
| Coverage, worst liquidity bucket | **0.884** |
| Coverage across **25 unseen markets** | 0.887 – 0.921 (mean **0.902**) |
| Book shifted from 10% → 90% illiquid | ours **0.898 → 0.885** · plain conformal 0.934 → 0.804 |
| Finite-sample theorem check | ✅ inside the band in all 3 buckets |
| Price MAE vs rating × sector baseline | **2.55** vs 3.41 pts |
| Abstain gate (4-pt policy) | MAE **0.49** when priced vs 3.45 when refused |

> ⚠️ All figures come from a seeded synthetic market and say nothing about real Yubi data.

## 🚀 Quick start

```bash
pip install -r requirements.lock      # Python 3.12 · numpy + scipy at runtime
make test                             # ✅ 47 unit / property / invariant / regression tests (~30 s)
make run                              # 📊 end-to-end (~10 s): results/report.html, report.json, latency.json
make robustness                       # 🌍 25 unseen markets (~2-3 min), refreshes the report
make value                            # 💰 price one bond from its term sheet
```

<details>
<summary>🪟 Windows (no make) · 🐳 Docker</summary>

```bat
set PYTHONPATH=src
python -m pytest -q
python -m yubi_p2.run
python -m yubi_p2.robustness
```

```bash
docker build -t yubi-p2 . && docker run --rm -v $PWD/results:/app/results yubi-p2
```
</details>

## 💰 Value your own bond

```bash
python -m yubi_p2.value --rating A --sector Financials --maturity 2031-06-30 \
    --coupon 0.085 --liquidity 0.8 --issue-size 900   # optional: --freq --daycount --alpha --max-width
```

| Outcome | What you get |
|---|---|
| ✅ `PRICED` | clean & dirty price, 90% price interval, z-spread & yield, duration, convexity, 3 nearest comparables, and the **spread drivers** (each feature's exact multiplicative effect) |
| 🛑 `ABSTAIN` | the reason (`interval_too_wide` · `out_of_support` · `calibration_set_too_small_for_alpha`) and an indicative mid labelled *not a quote*. No price is ever released. |

Invalid term sheets are rejected with every problem listed at once.

## 🏗️ Architecture

```
  Term sheet ──► Bond core ──────────────► Spread model ─────────────► Mondrian conformal ──────► Price or abstain
  rating         schedule (EOM-aware)      ridge on log z-spread       score |y−μ|/σ per          monotone map to price
  sector         cash flows, accrued       λ by 5-fold CV              liquidity bucket           gates: too wide ·
  maturity       5 day-count conventions   + scale model on            finite-sample quantile     out of support ·
  liquidity      bootstrapped curve        out-of-fold residuals       ⌈(n+1)(1−α)⌉ / n           calibration too small
```

```
src/yubi_p2/
├── daycount.py · schedule.py · bond.py · curve.py   🧮 bond math (30/360 US, 30E/360, ACT/360, ACT/365F, ACT/ACT ISDA)
├── synth.py                                          🎲 seeded synthetic credit market
├── model.py                                          🧠 ridge + scale model + Mondrian conformal + support gate
├── valuation.py                                      💵 spread interval → price interval, abstain gate
├── value.py                                          💰 term-sheet CLI for a single bond
├── pipeline.py · run.py · report.py                  📊 orchestration, evaluation studies, HTML report
└── robustness.py                                     🌍 25-market generalisation study
tests/                                                ✅ bond math, uncertainty invariants, engine extensions
```

## ✅ Verification

- 🧪 **47 tests**: Hypothesis property tests, exact `Fraction` arithmetic parity, invariants and regression tests.
- 📐 **The theorem, checked**: re-drawing the calibration/test split 400 times, coverage in every bucket lands in
  [1−α, 1−α+1/(n+1)].
- 🔁 **Deterministic**: `report.json` is byte-identical across runs *and* machines (10 significant digits, LF endings),
  checked Linux vs Windows.
- 🐳 **CI on every push**: GitHub Actions builds the Docker image, runs the tests inside it, times the one-command
  run and checks `report.json` is byte-identical to the committed one.
- 🧊 **Clean-room check**: a fresh clone installed only from `requirements.lock` passes every test and regenerates
  the committed report byte for byte.

## 📚 Learn more

The full write-up ([SUBMISSION.md](SUBMISSION.md)) covers the design, invariants, benchmarks, trade-offs, scalability
limits and the assistance audit log. Dependencies are pinned in `pyproject.toml` and `requirements.lock`; the
Docker base image is pinned to a patch version.

<p align="center">Made with ❤️ by <b>Parth Mishra</b></p>
