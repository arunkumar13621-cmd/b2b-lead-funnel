import math

import numpy as np
import pytest

from funnel import stats


def test_wilson_matches_known_values():
    lo, hi = stats.wilson(10, 100)
    assert lo == pytest.approx(0.0552, abs=5e-4)
    assert hi == pytest.approx(0.1744, abs=5e-4)


def test_wilson_handles_zero_successes():
    lo, hi = stats.wilson(0, 10)
    assert lo == 0.0
    assert hi == pytest.approx(0.2775, abs=5e-4)


def test_two_proportion_test_known_value():
    diff, p = stats.two_proportion_test(30, 100, 20, 100)
    assert diff == pytest.approx(0.10)
    assert p == pytest.approx(0.1025, abs=5e-4)


def test_two_proportion_test_is_symmetric():
    _, p1 = stats.two_proportion_test(30, 100, 20, 100)
    _, p2 = stats.two_proportion_test(20, 100, 30, 100)
    assert p1 == pytest.approx(p2)


def test_holm_adjustment_keeps_order_and_is_monotone():
    assert stats.holm([0.01, 0.04, 0.03, 0.005]) == pytest.approx([0.03, 0.06, 0.06, 0.02])


def test_holm_caps_at_one():
    assert max(stats.holm([0.5, 0.6, 0.9])) == 1.0


def test_p_chart_limits():
    centre, lcl, ucl = stats.p_chart_limits(120, 1000, 1000)
    assert centre == pytest.approx(0.12)
    assert lcl == pytest.approx(0.12 - 3 * math.sqrt(0.12 * 0.88 / 1000))
    assert ucl == pytest.approx(0.12 + 3 * math.sqrt(0.12 * 0.88 / 1000))


def test_sample_size_matches_textbook_value():
    assert stats.sample_size_per_arm(0.10, 0.15) == 686


def test_sample_size_grows_as_lift_shrinks():
    assert stats.sample_size_per_arm(0.08, 0.10) > stats.sample_size_per_arm(0.08, 0.12)


def test_beta_binomial_fit_recovers_a_known_prior():
    rng = np.random.default_rng(1)
    p = rng.beta(2, 18, 3000)
    n = np.full(3000, 60)
    k = rng.binomial(n, p)
    a, b = stats.fit_beta_binomial(k, n)
    assert a / (a + b) == pytest.approx(0.10, abs=0.01)
    assert a + b == pytest.approx(20, rel=0.25)


def test_beta_posterior_with_no_data_is_the_prior():
    mean, lo, hi = stats.beta_posterior(1, 1, 0, 0, level=0.9)
    assert (mean, lo, hi) == pytest.approx((0.5, 0.05, 0.95))


def test_small_pages_shrink_more_than_big_pages():
    a, b = 2.0, 18.0
    small = stats.beta_posterior(a, b, 3, 10)[0]       # raw 30%
    big = stats.beta_posterior(a, b, 300, 1000)[0]     # raw 30%
    assert small < big < 0.30


def test_product_interval_is_reproducible_and_brackets_the_estimate():
    first = stats.product_interval(120, 1000, 50, 100, draws=2000, seed=3)
    again = stats.product_interval(120, 1000, 50, 100, draws=2000, seed=3)
    assert first == again
    est, lo, hi = first
    assert est == pytest.approx(60.0)
    assert lo < est < hi


def test_mantel_haenszel_single_table_is_the_plain_odds_ratio():
    odds, _, _ = stats.mantel_haenszel([(20, 80, 10, 90)])
    assert odds == pytest.approx(20 * 90 / (80 * 10))


def test_mantel_haenszel_no_effect():
    odds, _, p = stats.mantel_haenszel([(10, 90, 10, 90), (30, 70, 30, 70)])
    assert odds == pytest.approx(1.0)
    assert p > 0.5
