"""Small, tested statistics helpers. Nothing here knows about the data."""
from __future__ import annotations

import math

import numpy as np
from scipy import optimize, special, stats


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    """Wilson score interval for k successes out of n."""
    if n <= 0:
        return (float("nan"), float("nan"))
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def two_proportion_test(k1: int, n1: int, k2: int, n2: int) -> tuple[float, float]:
    """Pooled two-sided z test. Returns (difference p1 - p2, p-value)."""
    p1, p2 = k1 / n1, k2 / n2
    pooled = (k1 + k2) / (n1 + n2)
    se = math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    if se == 0:
        return (p1 - p2, 1.0)
    z = (p1 - p2) / se
    return (p1 - p2, 2 * stats.norm.sf(abs(z)))


def holm(pvalues: list[float]) -> list[float]:
    """Holm step-down adjusted p-values, returned in the original order."""
    m = len(pvalues)
    order = sorted(range(m), key=lambda i: pvalues[i])
    adjusted = [0.0] * m
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * pvalues[i]))
        adjusted[i] = running
    return adjusted


def p_chart_limits(k_base: int, n_base: int, n: int, sigmas: float = 3.0) -> tuple[float, float, float]:
    """Centre line and limits for a proportion chart with a fixed baseline."""
    p = k_base / n_base
    half = sigmas * math.sqrt(p * (1 - p) / n)
    return (p, max(0.0, p - half), min(1.0, p + half))


def fit_beta_binomial(k: np.ndarray, n: np.ndarray) -> tuple[float, float]:
    """Maximum likelihood fit of a beta prior shared by many groups."""
    k = np.asarray(k, dtype=float)
    n = np.asarray(n, dtype=float)

    def negloglik(theta):
        a, b = np.exp(theta)
        return -np.sum(special.betaln(k + a, n - k + b) - special.betaln(a, b))

    p0 = max(min(k.sum() / n.sum(), 0.99), 0.01)
    start = np.log([p0 * 10, (1 - p0) * 10])
    res = optimize.minimize(negloglik, start, method="Nelder-Mead",
                            options={"xatol": 1e-9, "fatol": 1e-9, "maxiter": 20000})
    a, b = np.exp(res.x)
    return float(a), float(b)


def beta_posterior(a: float, b: float, k: int, n: int, level: float = 0.9) -> tuple[float, float, float]:
    """Posterior mean and equal-tailed interval for one group."""
    post = stats.beta(a + k, b + n - k)
    tail = (1 - level) / 2
    return (float(post.mean()), float(post.ppf(tail)), float(post.ppf(1 - tail)))


def sample_size_per_arm(p1: float, p2: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Leads needed in each version of a two-version test (two-sided)."""
    za = stats.norm.ppf(1 - alpha / 2)
    zb = stats.norm.ppf(power)
    pbar = (p1 + p2) / 2
    top = za * math.sqrt(2 * pbar * (1 - pbar)) + zb * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))
    return math.ceil(top ** 2 / (p1 - p2) ** 2)


def product_interval(k1: int, n1: int, k2: int, n2: int, draws: int = 4000,
                     seed: int = 7, scale: float = 1000.0) -> tuple[float, float, float]:
    """Estimate and parametric-bootstrap 95% interval for scale * (k1/n1) * (k2/n2)."""
    rng = np.random.default_rng(seed)
    p1, p2 = k1 / n1, k2 / n2
    sim = rng.binomial(n1, p1, draws) / n1 * rng.binomial(n2, p2, draws) / n2 * scale
    return (scale * p1 * p2, float(np.percentile(sim, 2.5)), float(np.percentile(sim, 97.5)))


def mantel_haenszel(tables: list[tuple[int, int, int, int]]) -> tuple[float, float, float]:
    """Common odds ratio and CMH test across strata.

    Each table is (a, b, c, d): exposed yes/no, then unexposed yes/no.
    Returns (odds ratio, chi-square with continuity correction, p-value).
    """
    num = den = diff = var = 0.0
    for a, b, c, d in tables:
        n = a + b + c + d
        if n < 2 or (a + b) == 0 or (c + d) == 0:
            continue
        num += a * d / n
        den += b * c / n
        diff += a - (a + b) * (a + c) / n
        var += (a + b) * (c + d) * (a + c) * (b + d) / (n * n * (n - 1))
    odds = num / den if den else float("inf")
    chi2 = (abs(diff) - 0.5) ** 2 / var if var else 0.0
    return (odds, chi2, float(stats.chi2.sf(chi2, 1)))
