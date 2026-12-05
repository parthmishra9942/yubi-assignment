from datetime import date, timedelta
from fractions import Fraction

import numpy as np
import pytest
from hypothesis import given, settings, strategies as st

from yubi_p2.bond import Bond, cashflows, clean_from_yield, convexity, modified_duration, yield_from_clean
from yubi_p2.curve import Curve, Leg
from yubi_p2.daycount import year_fraction, days_30_360_us, days_30e_360
from yubi_p2.schedule import coupon_dates

dates = st.dates(min_value=date(1990, 1, 1), max_value=date(2060, 12, 31))


def test_30_360_known_values():
    assert days_30_360_us(date(2026, 1, 31), date(2026, 3, 31)) == 60
    assert days_30_360_us(date(2026, 2, 28), date(2026, 3, 31)) == 30   # last-Feb: d1 -> 30, which then forces d2 31 -> 30
    assert days_30e_360(date(2026, 1, 30), date(2026, 3, 31)) == 60
    assert year_fraction(date(2026, 1, 1), date(2026, 4, 1), "ACT/360") == 90 / 360


def test_act_act_whole_years_exact():
    assert year_fraction(date(2023, 1, 1), date(2025, 1, 1), "ACT/ACT") == pytest.approx(2.0, abs=1e-15)


@given(dates, dates, dates)
def test_act_act_isda_is_additive(a, b, c):
    a, b, c = sorted([a, b, c])
    assert year_fraction(a, b, "ACT/ACT") + year_fraction(b, c, "ACT/ACT") == pytest.approx(year_fraction(a, c, "ACT/ACT"), abs=1e-12)


def test_unknown_convention_rejected():
    with pytest.raises(ValueError):
        year_fraction(date(2026, 1, 1), date(2026, 2, 1), "BOGUS")


def test_schedule_regular_and_eom():
    prev, fut = coupon_dates(date(2030, 5, 15), 2, date(2026, 6, 30))
    assert prev == date(2026, 5, 15) and fut[0] == date(2026, 11, 15) and fut[-1] == date(2030, 5, 15)
    _, fut = coupon_dates(date(2031, 2, 28), 2, date(2026, 6, 30))
    assert date(2026, 8, 31) in fut   # EOM maturity -> EOM coupons


@given(st.dates(min_value=date(2027, 1, 1), max_value=date(2050, 12, 31)), st.sampled_from([1, 2, 4, 12]),
       st.integers(min_value=1, max_value=400))
def test_schedule_properties(mat, freq, offset):
    settle = mat - timedelta(days=offset * 7)
    prev, fut = coupon_dates(mat, freq, settle)
    assert prev <= settle < fut[0] and fut[-1] == mat and fut == sorted(set(fut))
    gap = (fut[0] - prev).days
    assert 27 * (12 // freq) <= gap <= 32 * (12 // freq)


def test_par_bond_prices_to_par_on_coupon_date():
    b = Bond(date(2031, 6, 30), 0.06, 2, "30/360")
    assert clean_from_yield(b, date(2026, 6, 30), 0.06) == pytest.approx(100.0, abs=1e-10)


def test_exact_rational_parity():
    """Float engine vs exact Fraction arithmetic on a coupon date."""
    y, c = Fraction(5, 100), Fraction(7, 100)
    v = 1 + y / 2
    exact = sum((c * 100 / 2) / v**i for i in range(1, 11)) + 100 / v**10
    got = clean_from_yield(Bond(date(2031, 6, 30), 0.07, 2, "30/360"), date(2026, 6, 30), 0.05)
    assert got == pytest.approx(float(exact), abs=1e-9)


def test_accrued_exact():
    f = cashflows(Bond(date(2030, 5, 15), 0.08, 2, "30/360"), date(2026, 6, 30))
    assert f.accrued == pytest.approx(1.0, abs=1e-12)   # 45/180 of a 4.0 coupon


@settings(max_examples=200, deadline=None)
@given(st.floats(0.0, 0.2), st.floats(0.001, 0.3), st.sampled_from([1, 2, 4]), st.integers(30, 9000),
       st.sampled_from(["30/360", "ACT/ACT", "ACT/365F"]))
def test_ytm_roundtrip_and_monotone(cpn, y, freq, days, dc):
    s = date(2026, 6, 30)
    b = Bond(s + timedelta(days=days), cpn, freq, dc)
    p = clean_from_yield(b, s, y)
    assert yield_from_clean(b, s, p) == pytest.approx(y, abs=1e-9)
    assert clean_from_yield(b, s, y + 0.001) < p


def test_duration_convexity_match_finite_differences():
    s, b, y, h = date(2026, 6, 30), Bond(date(2036, 3, 15), 0.07, 2, "ACT/ACT"), 0.065, 1e-5
    p = lambda yy: clean_from_yield(b, s, yy)
    dirty = p(y) + cashflows(b, s).accrued
    assert modified_duration(b, s, y) == pytest.approx(-(p(y + h) - p(y - h)) / (2 * h) / dirty, rel=1e-6)
    assert convexity(b, s, y) == pytest.approx((p(y + h) - 2 * p(y) + p(y - h)) / h**2 / dirty, rel=1e-4)


def test_curve_reprices_par_instruments():
    tenors = np.array([0.5, 1, 2, 5, 10.0])
    cv = Curve.from_par_yields(tenors, np.array([0.06, 0.062, 0.064, 0.068, 0.07]))
    for n in (1, 4, 10, 20):
        t = cv.grid[:n]
        c = float(cv.par_yield(t[-1])) * 0.5
        assert c * cv.df(t).sum() + cv.df(t[-1]) == pytest.approx(1.0, abs=1e-12)


@given(st.floats(-0.01, 0.5))
def test_z_spread_roundtrip_and_monotone(s):
    cv = Curve.from_par_yields([0.5, 5, 10, 30], [0.06, 0.065, 0.07, 0.072])
    leg = Leg.build(cashflows(Bond(date(2033, 1, 15), 0.08, 2, "30/360"), date(2026, 6, 30)), cv)
    p = float(leg.clean_price(s)[0])
    assert leg.z_spread(p) == pytest.approx(s, abs=1e-9)
    assert float(leg.clean_price(s + 0.001)[0]) < p
