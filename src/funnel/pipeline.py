"""Run everything: models, checks, analysis, charts, dashboard."""
from __future__ import annotations

import json
from datetime import date, datetime

import numpy as np
import pandas as pd

from . import analysis as A
from . import charts as C
from .checks import run_checks, to_frame
from .config import Config
from .dashboard import render_dashboard
from .models import build


class ChecksFailed(RuntimeError):
    pass


def _jsonable(obj):
    if isinstance(obj, (datetime, date, pd.Timestamp)):
        return obj.isoformat()
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    raise TypeError(type(obj))


def analyse(con, cfg: Config, cov: dict) -> dict:
    """All findings as plain tables and numbers (no files written)."""
    ch = A.channel_table(con, cfg)
    monthly, monthly_info = A.monthly(con, cfg)
    signal_months = [s["contact_month"] for s in monthly_info["signals"]]
    mix = A.mix_decomposition(con, cfg, signal_months[0]) if signal_months else None
    pages, pages_info = A.landing_pages(con, cfg)
    within, within_info = A.biggest_pages_within_channel(con, cfg)
    n_months = int(monthly.in_cohort.sum())
    ab, ab_info = A.ab_test_plan(within, cfg, n_months)
    tts, tts_info = A.time_to_sign(con)
    low = ch[ch.channel.isin(["Social", "Email", "Display and other"])]
    search = ch[ch.channel.isin(["Organic search", "Paid search"])]
    return {
        "tables": {"channels": ch, "monthly": monthly, "landing_pages": pages,
                   "biggest_pages_by_channel": within, "ab_test_sizes": ab, "time_to_sign": tts},
        "summary": {
            "coverage": cov,
            "overall": A.overall(con, cfg),
            "monthly": monthly_info,
            "mix": mix,
            "landing_pages": pages_info,
            "biggest_pages": within_info,
            "ab_test": ab_info,
            "time_to_sign": tts_info,
            "naive": A.naive_view(con),
            "seller_sales": A.seller_sales(con),
            "low_signing_channels": {
                "channels": low.channel.tolist(),
                "share_of_leads": float(low.leads.sum() / ch.leads.sum()),
                "share_of_signed": float(low.signed_in_window.sum() / ch.signed_in_window.sum()),
                "signed_rate": float(low.signed_in_window.sum() / low.leads.sum()),
            },
            "search": {
                "share_of_leads": float(search.leads.sum() / ch.leads.sum()),
                "share_of_signed": float(search.signed_in_window.sum() / ch.signed_in_window.sum()),
            },
        },
    }


def make_charts(res: dict) -> dict[str, str]:
    t, s = res["tables"], res["summary"]
    ch = t["channels"]
    ov = s["overall"]

    def ch_tip(r):
        return [r.channel, f"{r.leads:,} leads ({C.pct(r.share_of_leads)} of 2018 leads)",
                f"Signed within 90 days: {r.signed_in_window} ({C.pct(r.signed_rate)})",
                f"Sold within 90 days of signing: {r.active_sellers} of {r.deals_scored} ({C.pct(r.active_rate)})",
                f"Active sellers per 1,000 leads: {r.active_per_1000:.0f} (95% interval {r.active_per_1000_lo:.0f} to {r.active_per_1000_hi:.0f})"]

    yield_rows = [{"label": r.channel, "value": r.active_per_1000, "lo": r.active_per_1000_lo,
                   "hi": r.active_per_1000_hi, "tip": ch_tip(r)}
                  for r in ch.sort_values("active_per_1000", ascending=False).itertuples()]
    signed_rows = [{"label": r.channel, "value": r.signed_rate, "lo": r.signed_rate_lo,
                    "hi": r.signed_rate_hi, "tip": ch_tip(r)}
                   for r in ch.sort_values("signed_rate", ascending=False).itertuples()]
    m = t["monthly"]
    months = []
    for r in m.itertuples():
        label = r.contact_month.strftime("%b")
        tip = [r.contact_month.strftime("%B %Y"), f"{r.leads:,} leads, {r.signed_in_window} signed within 90 days",
               f"Share signed: {C.pct(r.signed_rate)}"]
        if r.in_cohort:
            tip.append(f"Limits: {C.pct(r.lcl)} to {C.pct(r.ucl)} ({r.signal})")
        else:
            tip.append("Not scored: the deals file has no wins before Dec 5, 2017")
        months.append({"label": label, "rate": r.signed_rate, "scored": bool(r.in_cohort), "lcl": r.lcl,
                       "ucl": r.ucl, "signal": r.signal, "tip": tip,
                       "note": f"{r.contact_month.strftime('%b')} {C.pct(r.signed_rate)}, under the {C.pct(r.lcl)} limit"})
    pages = t["landing_pages"]
    group_name = {"clearly above": "Clearly above average", "not clearly different": "Not clearly different",
                  "clearly below": "Clearly below average"}
    page_rows = [{"label": f"{r.landing_page_id[:6]} ({r.leads:,})", "value": r.adjusted_rate,
                  "lo": r.interval_lo, "hi": r.interval_hi, "group": group_name[r.verdict],
                  "tip": [f"Landing page {r.landing_page_id}", f"{r.leads:,} leads, {r.signed_in_window} signed within 90 days",
                          f"Raw share: {C.pct(r.raw_rate)}",
                          f"Adjusted: {C.pct(r.adjusted_rate)} (90% interval {C.pct(r.interval_lo)} to {C.pct(r.interval_hi)})",
                          f"Most leads from: {r.main_channel}"]}
                 for r in pages.itertuples()]
    tts = t["time_to_sign"]
    tts_rows = [{"label": r.days_bucket, "value": r.share,
                 "tip": [f"{r.days_bucket} days", f"{r.deals} deals ({C.pct(r.share)} of 2018 leads that signed)"]}
                for r in tts.itertuples()]
    return {
        "yield": C.hbar_interval(
            yield_rows, cid="yield", title="Active sellers per 1,000 leads, by lead source",
            desc="Leads from Jan to May 2018. Active means the seller signed within 90 days of first contact and made a "
                 "first sale within 90 days of signing. Whiskers show 95% intervals.",
            value_fmt=lambda v: f"{v:.0f}", axis_fmt=lambda v: f"{v:.0f}",
            ref_value=ov["active_per_1000"], ref_label=f"All 2018 leads: {ov['active_per_1000']:.0f}",
            axis_title="Active sellers per 1,000 leads (95% interval)"),
        "signed": C.hbar_interval(
            signed_rows, cid="signed", title="Share of leads that signed within 90 days, by lead source",
            desc="Leads from Jan to May 2018 with 95% Wilson intervals.",
            value_fmt=lambda v: C.pct(v), axis_fmt=lambda v: C.pct(v, 0),
            ref_value=ov["signed_rate"], ref_label=f"All 2018 leads: {C.pct(ov['signed_rate'])}",
            axis_title="Share signed within 90 days of first contact (95% interval)"),
        "monthly": C.control_chart(
            months, cid="monthly", title="Share of leads signed within 90 days, by month of first contact",
            desc="Jun 2017 to May 2018. Months before Jan 2018 are not scored because the deals file starts in Dec 2017. "
                 "Baseline and 3-sigma limits come from Jan to Apr 2018.",
            baseline=s["monthly"]["baseline_rate"], baseline_label=f"Baseline {C.pct(s['monthly']['baseline_rate'])}",
            width=980),
        "pages": C.dot_interval(
            page_rows, cid="pages", title=f"Landing pages with {s['landing_pages']['min_leads']}+ leads: share signed within 90 days",
            desc="Adjusted with a beta-binomial model so pages with few leads are pulled toward the average. "
                 "Lines show 90% intervals.",
            ref_value=s["landing_pages"]["cohort_rate"], ref_label=f"All 2018 leads: {C.pct(s['landing_pages']['cohort_rate'])}",
            groups=[("Clearly above average", "s1"), ("Not clearly different", "sn"), ("Clearly below average", "s2")],
            axis_title="Share signed within 90 days, adjusted (90% interval)"),
        "time_to_sign": C.columns(
            tts_rows, cid="tts", title="How long 2018 leads took to sign",
            desc="Days from first contact to signed deal for 2018 leads that signed.",
            axis_title="Days from first contact to signed deal"),
    }


def run(cfg: Config | None = None, write: bool = True) -> dict:
    cfg = cfg or Config()
    con, cov = build(cfg)
    checks = to_frame(run_checks(con, cfg, cov))
    if (checks.status == "fail").any():
        failed = checks.loc[checks.status == "fail", "id"].tolist()
        raise ChecksFailed(f"Error-level data checks failed: {failed}")
    res = analyse(con, cfg, cov)
    res["checks"] = checks
    res["charts"] = make_charts(res)
    if write:
        out = cfg.results_dir
        (out / "charts").mkdir(parents=True, exist_ok=True)
        checks.to_csv(out / "data_checks.csv", index=False)
        for name, df in res["tables"].items():
            df.to_csv(out / f"{name}.csv", index=False, float_format="%.6g")
        for name, svg in res["charts"].items():
            (out / "charts" / f"{name}.svg").write_text(svg)
        summary = dict(res["summary"])
        summary["checks"] = checks.status.value_counts().to_dict()
        (out / "summary.json").write_text(json.dumps(summary, indent=2, default=_jsonable) + "\n")
        (out / "dashboard.html").write_text(render_dashboard(res))
    return res
