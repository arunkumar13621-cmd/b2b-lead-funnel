"""Turn the reporting tables into findings with uncertainty attached."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import stats
from .config import REFERENCE_CHANNEL, Config


def overall(con, cfg: Config) -> dict:
    leads, signed = con.execute(
        "SELECT SUM(leads), SUM(signed_in_window) FROM mart_channel").fetchone()
    scored, active, sales = con.execute(
        "SELECT SUM(deals_scored), SUM(active_sellers), SUM(sales_in_window) FROM mart_channel").fetchone()
    est, lo, hi = stats.product_interval(int(signed), int(leads), int(active), int(scored),
                                         cfg.bootstrap_draws, cfg.seed)
    s_lo, s_hi = stats.wilson(int(signed), int(leads))
    a_lo, a_hi = stats.wilson(int(active), int(scored))
    med = con.execute("""SELECT MEDIAN(days_to_sign) FROM int_lead_outcomes
                         WHERE in_cohort AND signed_in_window""").fetchone()[0]
    return {
        "cohort_leads": int(leads), "signed_in_window": int(signed),
        "signed_rate": signed / leads, "signed_rate_ci": [s_lo, s_hi],
        "deals_scored": int(scored), "active_sellers": int(active),
        "active_rate": active / scored, "active_rate_ci": [a_lo, a_hi],
        "active_per_1000": est, "active_per_1000_ci": [lo, hi],
        "median_days_to_sign": float(med),
        "sales_in_window_total": round(float(sales), 2),
    }


def channel_table(con, cfg: Config) -> pd.DataFrame:
    df = con.execute("SELECT * FROM mart_channel ORDER BY channel_order").df()
    ref = df.loc[df.channel == REFERENCE_CHANNEL].iloc[0]
    rows = []
    for r in df.itertuples():
        s_lo, s_hi = stats.wilson(r.signed_in_window, r.leads)
        a_lo, a_hi = stats.wilson(r.active_sellers, r.deals_scored)
        est, lo, hi = stats.product_interval(r.signed_in_window, r.leads, r.active_sellers,
                                             r.deals_scored, cfg.bootstrap_draws, cfg.seed)
        rows.append({
            "channel": r.channel, "leads": r.leads, "share_of_leads": r.leads / df.leads.sum(),
            "signed_in_window": r.signed_in_window, "signed_rate": r.signed_in_window / r.leads,
            "signed_rate_lo": s_lo, "signed_rate_hi": s_hi,
            "median_days_to_sign": r.median_days_to_sign,
            "deals_scored": r.deals_scored, "active_sellers": r.active_sellers,
            "active_rate": r.active_sellers / r.deals_scored if r.deals_scored else np.nan,
            "active_rate_lo": a_lo, "active_rate_hi": a_hi,
            "active_per_1000": est, "active_per_1000_lo": lo, "active_per_1000_hi": hi,
        })
    out = pd.DataFrame(rows)
    # Compare every channel with organic search, then adjust for the number of comparisons.
    others = out.index[out.channel != REFERENCE_CHANNEL]
    for metric, k, n in (("signed", "signed_in_window", "leads"), ("active", "active_sellers", "deals_scored")):
        raw = []
        for i in others:
            _, p = stats.two_proportion_test(int(out.at[i, k]), int(out.at[i, n]), int(ref[k]), int(ref[n]))
            raw.append(p)
        adj = stats.holm(raw)
        out[f"{metric}_p_vs_organic"] = np.nan
        out[f"{metric}_p_holm"] = np.nan
        out.loc[others, f"{metric}_p_vs_organic"] = raw
        out.loc[others, f"{metric}_p_holm"] = adj
    return out


def monthly(con, cfg: Config) -> tuple[pd.DataFrame, dict]:
    df = con.execute("SELECT * FROM mart_monthly ORDER BY contact_month").df()
    df["signed_rate"] = df.signed_in_window / df.leads
    base = df[df.in_cohort & (df.contact_month <= pd.Timestamp(cfg.baseline_end))]
    k_base, n_base = int(base.signed_in_window.sum()), int(base.leads.sum())
    centre, lcls, ucls = [], [], []
    for r in df.itertuples():
        c, lo, hi = stats.p_chart_limits(k_base, n_base, int(r.leads))
        centre.append(c), lcls.append(lo), ucls.append(hi)
    df["baseline"], df["lcl"], df["ucl"] = centre, lcls, ucls
    df["signal"] = np.where(~df.in_cohort, "not scored",
                    np.where(df.signed_rate < df.lcl, "below limit",
                    np.where(df.signed_rate > df.ucl, "above limit", "in range")))
    info = {"baseline_months": [d.strftime("%Y-%m") for d in base.contact_month],
            "baseline_rate": k_base / n_base, "baseline_signed": k_base, "baseline_leads": n_base,
            "signals": df.loc[df.in_cohort & (df.signal != "in range"),
                              ["contact_month", "signed_rate", "lcl", "ucl", "signal"]]
                       .assign(contact_month=lambda t: t.contact_month.dt.strftime("%Y-%m"))
                       .to_dict("records")}
    return df, info


def mix_decomposition(con, cfg: Config, month: str) -> dict:
    """Split a month's change from the baseline into channel mix and within-channel change."""
    mc = con.execute("SELECT * FROM mart_monthly_channel").df()
    mc["month"] = mc.contact_month.dt.strftime("%Y-%m")
    base = mc[mc.contact_month <= pd.Timestamp(cfg.baseline_end)].groupby("channel")[["leads", "signed_in_window"]].sum()
    base_rate = base.signed_in_window / base.leads
    cur = mc[mc.month == month].set_index("channel")
    mix = cur.leads / cur.leads.sum()
    expected = float((mix * base_rate.reindex(mix.index)).sum())
    actual = float(cur.signed_in_window.sum() / cur.leads.sum())
    baseline = float(base.signed_in_window.sum() / base.leads.sum())
    base_mix = base.leads / base.leads.sum()
    within = (cur.signed_in_window / cur.leads - base_rate.reindex(cur.index)).rename("change")
    return {
        "month": month, "baseline_rate": baseline, "actual_rate": actual,
        "expected_rate_from_mix": expected,
        "mix_effect": expected - baseline, "within_channel_effect": actual - expected,
        "mix_shift": {c: float(mix.get(c, 0) - base_mix.get(c, 0)) for c in base_mix.index},
        "within_channel_change": {c: float(v) for c, v in within.items()},
    }


def landing_pages(con, cfg: Config) -> tuple[pd.DataFrame, dict]:
    pages = con.execute("SELECT * FROM mart_landing_pages").df()
    a, b = stats.fit_beta_binomial(pages.signed_in_window.to_numpy(), pages.leads.to_numpy())
    cohort_rate = pages.signed_in_window.sum() / pages.leads.sum()
    big = pages[pages.leads >= cfg.min_page_leads].copy()
    post = [stats.beta_posterior(a, b, int(k), int(n), cfg.credible_level)
            for k, n in zip(big.signed_in_window, big.leads)]
    big["raw_rate"] = big.signed_in_window / big.leads
    big["adjusted_rate"] = [p[0] for p in post]
    big["interval_lo"] = [p[1] for p in post]
    big["interval_hi"] = [p[2] for p in post]
    big["verdict"] = np.where(big.interval_lo > cohort_rate, "clearly above",
                      np.where(big.interval_hi < cohort_rate, "clearly below", "not clearly different"))
    big = big.sort_values("adjusted_rate", ascending=False).reset_index(drop=True)
    info = {
        "pages_in_cohort": int(len(pages)), "pages_shown": int(len(big)), "min_leads": cfg.min_page_leads,
        "leads_on_pages_shown": int(big.leads.sum()), "share_of_leads_on_pages_shown": float(big.leads.sum() / pages.leads.sum()),
        "pages_with_one_lead": int((pages.leads == 1).sum()),
        "prior_alpha": a, "prior_beta": b, "prior_mean": a / (a + b), "prior_strength": a + b,
        "cohort_rate": float(cohort_rate),
        "clearly_above": int((big.verdict == "clearly above").sum()),
        "clearly_below": int((big.verdict == "clearly below").sum()),
    }
    return big, info


def biggest_pages_within_channel(con, cfg: Config) -> tuple[pd.DataFrame, dict]:
    """Do the highest-volume pages still win when the lead source is held fixed?"""
    top = [r[0] for r in con.execute(
        f"SELECT landing_page_id FROM mart_landing_pages ORDER BY leads DESC, landing_page_id LIMIT {cfg.top_pages}").fetchall()]
    pc = con.execute("SELECT * FROM mart_page_channel").df()
    pc["group"] = np.where(pc.landing_page_id.isin(top), "biggest pages", "other pages")
    g = pc.groupby(["channel", "group"])[["leads", "signed_in_window"]].sum().unstack("group").fillna(0)
    rows, tables = [], []
    for ch in g.index:
        nt, kt = int(g.loc[ch, ("leads", "biggest pages")]), int(g.loc[ch, ("signed_in_window", "biggest pages")])
        no, ko = int(g.loc[ch, ("leads", "other pages")]), int(g.loc[ch, ("signed_in_window", "other pages")])
        rows.append({"channel": ch, "leads_biggest_pages": nt, "signed_biggest_pages": kt,
                     "rate_biggest_pages": kt / nt if nt else np.nan,
                     "leads_other_pages": no, "signed_other_pages": ko,
                     "rate_other_pages": ko / no if no else np.nan})
        tables.append((kt, nt - kt, ko, no - ko))
    odds, chi2, p = stats.mantel_haenszel(tables)
    df = pd.DataFrame(rows)
    unknown = df.loc[df.channel == "Unknown source"].iloc[0]
    tot_t = df.leads_biggest_pages.sum()
    info = {"biggest_page_ids": top, "mh_odds_ratio": odds, "mh_chi2": chi2, "mh_p": p,
            "leads_on_biggest_pages": int(tot_t),
            "share_of_cohort_leads": float(tot_t / (tot_t + df.leads_other_pages.sum())),
            "unknown_source_share_on_biggest_pages": float(unknown.leads_biggest_pages /
                                                          (unknown.leads_biggest_pages + unknown.leads_other_pages))}
    return df, info


def ab_test_plan(channel_pages: pd.DataFrame, cfg: Config, months_in_cohort: int) -> tuple[pd.DataFrame, dict]:
    org = channel_pages.loc[channel_pages.channel == REFERENCE_CHANNEL].iloc[0]
    base = org.rate_other_pages
    monthly_leads = org.leads_other_pages / months_in_cohort
    rows = []
    for lift in (0.02, 0.03, 0.04, 0.05):
        n = stats.sample_size_per_arm(base, base + lift)
        rows.append({"baseline_rate": base, "target_rate": base + lift, "lift_points": lift * 100,
                     "leads_per_version": n, "months_at_sample_volume": 2 * n / monthly_leads})
    return pd.DataFrame(rows), {"baseline_rate": float(base), "monthly_leads_available": float(monthly_leads)}


def time_to_sign(con) -> tuple[pd.DataFrame, dict]:
    df = con.execute("SELECT days_bucket, deals FROM mart_time_to_sign ORDER BY sort_key").df()
    df["share"] = df.deals / df.deals.sum()
    q = con.execute("""SELECT QUANTILE_CONT(days_to_sign, 0.25), MEDIAN(days_to_sign), QUANTILE_CONT(days_to_sign, 0.75),
                              COUNT(*), COUNT(*) FILTER (WHERE days_to_sign > 90)
                       FROM int_lead_outcomes WHERE in_cohort AND signed_ever""").fetchone()
    return df, {"q1": q[0], "median": q[1], "q3": q[2], "signed_ever": q[3], "signed_after_90_days": q[4]}


def naive_view(con) -> dict:
    """What a quick look at all leads would show, and why it misleads."""
    n, k = con.execute("SELECT COUNT(*), COUNT(*) FILTER (WHERE signed_ever) FROM int_lead_outcomes").fetchone()
    zero = con.execute("""SELECT COUNT(*), SUM(leads) FROM mart_monthly
                          WHERE NOT in_cohort AND signed_in_window = 0""").fetchone()
    pre = con.execute("""SELECT SUM(leads), SUM(signed_in_window) FROM mart_monthly WHERE NOT in_cohort""").fetchone()
    return {"all_leads": int(n), "all_signed_ever": int(k), "all_signed_rate": k / n,
            "months_with_zero_signed": int(zero[0]), "leads_in_zero_months": int(zero[1] or 0),
            "pre_cohort_leads": int(pre[0]), "pre_cohort_signed_in_window": int(pre[1]),
            "pre_cohort_rate": pre[1] / pre[0]}


def seller_sales(con) -> dict:
    r = con.execute("""
        SELECT COUNT(*) FILTER (WHERE active_in_window),
               MEDIAN(sales_in_window) FILTER (WHERE active_in_window),
               AVG(sales_in_window) FILTER (WHERE active_in_window),
               MAX(sales_in_window)
        FROM deal_activation WHERE in_cohort AND signed_in_window AND active_window_complete""").fetchone()
    return {"active_sellers": int(r[0]), "median_sales_active": round(float(r[1]), 2),
            "mean_sales_active": round(float(r[2]), 2), "max_sales": round(float(r[3]), 2)}
