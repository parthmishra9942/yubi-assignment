"""Units, refusal semantics, explanations, shift robustness, the finite-sample theorem and the term-sheet CLI."""
import json
from datetime import date

import numpy as np
import pytest

from yubi_p2 import run
from yubi_p2.model import BUCKETS, FEATURES, bucket, design
from yubi_p2.pipeline import Split, features, fit_valuer
from yubi_p2.robustness import one_market
from yubi_p2.value import TermSheet, main as value_main, value_term_sheet
from yubi_p2.valuation import value_one

ALPHA = 0.1
GOOD = TermSheet("A", "Financials", date(2031, 6, 30), 0.085, 0.8, 900.0)
OOD = TermSheet("CCC", "RealEstate", date(2055, 6, 30), 0.16, 0.02, 2.0)


def test_reported_spread_is_the_spread_that_produces_the_price(world):
    """Regression: spread_bps was once exp(log-bps) * 1e4, i.e. 10,000x too large."""
    m, sp, v = world
    te = sp.te[:200]
    p = v.predict(features(m, te), m.liq[te], ALPHA)
    for j, i in enumerate(te):
        x = value_one(p, j, m.legs[i], v.d_max, max_width=1e9)
        assert x.spread_bps == pytest.approx(m.legs[i].z_spread(x.price) * 1e4, rel=1e-8)
        assert 10 < x.spread_bps < 10_000


def test_refusal_for_tiny_alpha_carries_a_sane_indicative_price(world):
    """Regression: the infinite-quantile branch once priced at a spread 10,000x too wide."""
    m, sp, v = world
    i = sp.te[0]
    p = v.predict(features(m, np.array([i])), m.liq[[i]], 1e-6)
    x = value_one(p, 0, m.legs[i], v.d_max)
    assert x.abstain and x.reason == "calibration_set_too_small_for_alpha"
    assert x.price == pytest.approx(float(m.legs[i].clean_price(np.exp(p.mu[0]) / 1e4)[0]))
    assert 50 < x.price < 150 and not np.isfinite(x.width)


def test_empty_calibration_bucket_refuses_instead_of_borrowing(world):
    """No illiquid bond in calibration -> no guarantee for illiquid bonds -> abstain, never a pooled fallback."""
    m, sp, _ = world
    cal = sp.cal[bucket(m.liq[sp.cal]) != 0]
    v = fit_valuer(m, Split(sp.tr, cal, sp.te))
    ill, liq = sp.te[bucket(m.liq[sp.te]) == 0], sp.te[bucket(m.liq[sp.te]) == 2]
    assert not np.isfinite(v.predict(features(m, ill), m.liq[ill], ALPHA).q).any()
    assert np.isfinite(v.predict(features(m, liq), m.liq[liq], ALPHA).q).all()


def test_driver_attribution_is_exact(world):
    m, sp, v = world
    X = features(m, sp.te)
    assert X.shape[1] == len(FEATURES)
    assert np.allclose(v.mean.ym + v.mean.contributions(X).sum(1), v.mean.predict(X), atol=1e-12)


def test_finite_sample_theorem_holds_in_every_bucket(world):
    m, sp, v = world
    for e in run.exchangeability_check(v, m, sp, ALPHA, reps=300):
        tol = 4 * e["mc_std_err"]
        assert e["theory_lo"] - tol <= e["mean_coverage"] <= e["theory_hi"] + tol, e


def test_mondrian_survives_any_liquidity_mix_while_plain_does_not(world):
    m, sp, mond = world
    methods = {"A_plain_split_conformal": fit_valuer(m, sp, scale=False, mondrian=False),
               "B_normalised": fit_valuer(m, sp, scale=True, mondrian=False), "C_normalised_mondrian": mond}
    rows = run.shift_study(m, sp, methods, ALPHA, mixes=(0.1, 0.5, 0.9), reps=100)
    for r in rows:
        assert 0.86 <= r["C_normalised_mondrian"] <= 0.94, r
    assert rows[-1]["A_plain_split_conformal"] < 0.85 < rows[-1]["C_normalised_mondrian"]
    assert rows[0]["A_plain_split_conformal"] > rows[-1]["A_plain_split_conformal"] + 0.05   # plain drifts with the mix


def test_term_sheet_priced_output_is_internally_consistent(world):
    m, sp, v = world
    r = value_term_sheet(m, sp, v, GOOD)
    assert r["status"] == "PRICED" and r["liquidity_bucket"] == "liquid"
    lo, hi = r["interval_clean"]
    assert lo <= r["clean_price"] <= hi and hi - lo <= r["max_width_policy_pts"]
    z, y = r["z_spread_bps"], r["ytm"]
    assert z["lo"] <= z["mid"] <= z["hi"]
    assert y["at_hi_price"] < y["mid"] < y["at_lo_price"]             # higher price, lower yield
    assert r["dirty_price"] == pytest.approx(r["clean_price"] + r["accrued"], abs=1e-3)
    assert len(r["comparables"]) == 3 and r["modified_duration"] > 0


def test_term_sheet_out_of_support_is_refused_without_a_price(world):
    m, sp, v = world
    r = value_term_sheet(m, sp, v, OOD)
    assert r["status"] == "ABSTAIN" and r["reason"] == "out_of_support"
    assert "clean_price" not in r and "interval_clean" not in r
    assert r["support"]["knn_distance"] > r["support"]["limit"]


@pytest.mark.parametrize("bad", [
    dict(rating="ZZZ"), dict(sector="Crypto"), dict(maturity=date(2020, 1, 1)), dict(coupon=-0.01),
    dict(liquidity=1.5), dict(issue_size_cr=0.0), dict(freq=3), dict(daycount="ACT/366")])
def test_term_sheet_rejects_invalid_input(world, bad):
    m, sp, v = world
    ts = TermSheet(**{**GOOD.__dict__, **bad})
    with pytest.raises(ValueError):
        value_term_sheet(m, sp, v, ts)


def test_value_cli_end_to_end(capsys):
    assert value_main(["--rating", "BBB", "--sector", "NBFC", "--maturity", "2032-03-15", "--coupon", "0.095",
                       "--liquidity", "0.7", "--issue-size", "500", "--n", "3000", "--seed", "11"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["status"] in ("PRICED", "ABSTAIN") and out["coverage_target"] == pytest.approx(0.9)


def test_report_json_is_platform_stable(tmp_path):
    run.main(["--n", "1500", "--seed", "4", "--out", str(tmp_path)])
    raw = (tmp_path / "report.json").read_bytes()
    assert b"\r" not in raw and raw.endswith(b"\n")
    rep = json.loads(raw)
    assert run._stable(rep) == rep                                    # already rounded: re-rounding is a no-op
    assert "python" not in rep["env"]                                 # machine facts live in latency.json
    html = (tmp_path / "report.html").read_text(encoding="utf-8")
    assert "NO QUOTE" in html and "Finite-sample guarantee" in html


def test_unseen_market_smoke():
    r = one_market(3000, 99)
    assert 0.85 <= r["coverage"] <= 0.95
    assert all(0.8 <= r[f"coverage_{b}"] for b in BUCKETS)
    assert r["MAE_accepted"] < r["MAE_abstained"]
