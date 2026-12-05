import json
import numpy as np
import pytest

from yubi_p2 import run
from yubi_p2.model import bucket, conformal_quantile, design
from yubi_p2.pipeline import build, features, fit_valuer, make_split, target
from yubi_p2.valuation import value_one

ALPHA = 0.1


@pytest.fixture(scope="module")
def world():
    return build(4000, seed=11)


def test_conformal_quantile_finite_sample_rule():
    s = np.arange(1.0, 10.0)                       # n = 9
    assert conformal_quantile(s, 0.1) == 9.0       # ceil(10*0.9) = 9 -> max score
    assert conformal_quantile(s[:8], 0.1) == float("inf")   # too few points: refuse to be finite


def test_split_is_a_disjoint_partition():
    sp = make_split(4000, 11)
    allidx = np.concatenate([sp.tr, sp.cal, sp.te])
    assert len(set(allidx)) == len(allidx) == 4000


@pytest.mark.parametrize("seed", [11, 12, 13, 14])
def test_mondrian_coverage_in_every_liquidity_bucket(seed):
    m, sp, v = build(4000, seed)
    X, y = features(m, sp.te), target(m, sp.te)
    p = v.predict(X, m.liq[sp.te], ALPHA)
    hit = (y >= p.lo) & (y <= p.hi)
    assert 0.86 <= hit.mean() <= 0.94
    b = bucket(m.liq[sp.te])
    for i in range(3):
        assert hit[b == i].mean() >= 0.83, f"bucket {i} under-covers"


def test_plain_conformal_fails_where_mondrian_holds(world):
    """Documents WHY the design exists: unconditional validity hides illiquid under-coverage."""
    m, sp, mond = world
    plain = fit_valuer(m, sp, scale=False, mondrian=False)
    ill = sp.te[m.liq[sp.te] < 0.35]
    X, y = features(m, ill), target(m, ill)
    cov = lambda v: np.mean((lambda p: (y >= p.lo) & (y <= p.hi))(v.predict(X, m.liq[ill], ALPHA)))
    assert cov(plain) < 0.85 < cov(mond)


def test_intervals_are_nested_across_alpha(world):
    m, sp, v = world
    X, L = features(m, sp.te), m.liq[sp.te]
    a, b, c = (v.predict(X, L, al) for al in (0.2, 0.1, 0.05))
    assert np.all(b.lo <= a.lo + 1e-12) and np.all(c.lo <= b.lo + 1e-12)
    assert np.all(b.hi >= a.hi - 1e-12) and np.all(c.hi >= b.hi - 1e-12)


def test_price_interval_brackets_point_and_preserves_coverage_exactly(world):
    """Price is strictly decreasing in spread, so price-space coverage == spread-space coverage."""
    m, sp, v = world
    te = sp.te[:300]
    p = v.predict(features(m, te), m.liq[te], ALPHA)
    for j, i in enumerate(te):
        val = value_one(p, j, m.legs[i], v.d_max, max_width=1e9)
        assert val.lo <= val.price <= val.hi
        in_spread = p.lo[j] <= target(m, [i])[0] <= p.hi[j]
        in_price = val.lo - 1e-9 <= m.true_price(i) <= val.hi + 1e-9
        assert in_spread == in_price


def test_abstain_gate_invariants(world):
    m, sp, v = world
    te = sp.te
    p = v.predict(features(m, te), m.liq[te], ALPHA)
    rates = []
    for w in (1.0, 2.0, 4.0, 8.0):
        vals = [value_one(p, j, m.legs[i], v.d_max, w) for j, i in enumerate(te)]
        for j, x in enumerate(vals):
            if not x.abstain:
                assert x.width <= w and p.knn_dist[j] <= v.d_max      # never priced outside the policy
        rates.append(np.mean([not x.abstain for x in vals]))
    assert rates == sorted(rates)                                     # looser policy never accepts less


def test_out_of_distribution_bond_is_refused(world):
    m, sp, v = world
    X = design(np.array([6]), np.array([3]), np.array([29.0]), np.array([0.02]), np.array([2.0]))
    p = v.predict(X, np.array([0.02]), ALPHA)
    from yubi_p2.bond import Bond, cashflows
    from yubi_p2.curve import Leg
    from datetime import timedelta
    b = Bond(m.settle + timedelta(days=29 * 365), 0.16, 2, "30/360")
    x = value_one(p, 0, Leg.build(cashflows(b, m.settle), m.curve), v.d_max)
    assert x.abstain and x.reason == "out_of_support"


def test_too_small_calibration_set_never_returns_finite_interval(world):
    m, sp, v = world
    p = v.predict(features(m, sp.te[:5]), m.liq[sp.te[:5]], 1e-6)     # alpha so small that k > n
    assert not np.isfinite(p.q).any()
    x = value_one(p, 0, m.legs[sp.te[0]], v.d_max)
    assert x.abstain and x.reason == "calibration_set_too_small_for_alpha"


def test_pipeline_is_bit_deterministic(tmp_path):
    for d in ("a", "b"):
        run.main(["--n", "2500", "--seed", "5", "--out", str(tmp_path / d)])
    assert (tmp_path / "a/report.json").read_bytes() == (tmp_path / "b/report.json").read_bytes()
    assert json.loads((tmp_path / "a/report.json").read_text())["env"]["seed"] == 5


def test_different_seed_changes_world():
    a, b = build(1500, 1)[0], build(1500, 2)[0]
    assert not np.allclose(a.spread[:50], b.spread[:50])


def test_output_dir_may_be_nested_and_missing(tmp_path):
    run.main(["--n", "1500", "--seed", "3", "--out", str(tmp_path / "x" / "y" / "z")])
    assert (tmp_path / "x/y/z/report.html").exists()
