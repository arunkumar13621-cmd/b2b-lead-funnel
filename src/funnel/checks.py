"""Data checks that run before any metric is reported.

Status meanings:
  pass - the rule holds
  fail - an error-level rule is broken; the pipeline stops
  warn - a warning-level rule is broken; the metric design works around it
  info - a fact the reader needs to read the metrics correctly
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import pandas as pd

from .config import Config

HEX32 = "'^[0-9a-f]{32}$'"
KNOWN_ORDER_STATUS = ("delivered", "shipped", "canceled", "unavailable", "invoiced",
                      "processing", "created", "approved")


@dataclass
class Check:
    id: str
    title: str
    severity: str     # error | warning | info
    status: str       # pass | fail | warn | info
    observed: str
    note: str = ""


def _one(con, sql):
    return con.execute(sql).fetchone()


def _rule(cid, title, severity, ok, observed, note=""):
    if severity == "info":
        status = "info"
    elif ok:
        status = "pass"
    else:
        status = "fail" if severity == "error" else "warn"
    return Check(cid, title, severity, status, observed, note)


def run_checks(con, cfg: Config, cov: dict) -> list[Check]:
    exp = cfg.expected_rows
    out: list[Check] = []

    n, uniq, badhex = _one(con, f"""
        SELECT COUNT(*), COUNT(DISTINCT mql_id),
               COUNT(*) FILTER (WHERE NOT regexp_matches(COALESCE(mql_id, ''), {HEX32}))
        FROM stg_leads""")
    out.append(_rule("D01", "Lead file has the expected number of rows", "error",
                     n == exp["leads"], f"{n:,} rows (expected {exp['leads']:,})"))
    out.append(_rule("D02", "Lead IDs are unique 32-character hex keys", "error",
                     uniq == n and badhex == 0, f"{uniq:,} unique, {badhex} malformed"))

    bad_date, lo, hi = _one(con, """
        SELECT COUNT(*) FILTER (WHERE first_contact_date IS NULL), MIN(first_contact_date), MAX(first_contact_date)
        FROM stg_leads""")
    out.append(_rule("D03", "Every first contact date parses and sits between Jun 2017 and May 2018", "error",
                     bad_date == 0 and str(lo) >= "2017-06-01" and str(hi) <= "2018-05-31",
                     f"{bad_date} unparsed; range {lo} to {hi}"))

    bad_page, pages = _one(con, f"""
        SELECT COUNT(*) FILTER (WHERE NOT regexp_matches(COALESCE(landing_page_id, ''), {HEX32})),
               COUNT(DISTINCT landing_page_id) FROM stg_leads""")
    out.append(_rule("D04", "Every lead has a well-formed landing page ID", "error",
                     bad_page == 0, f"{bad_page} malformed; {pages} distinct pages"))

    unmapped = _one(con, "SELECT COUNT(*) FROM stg_leads l LEFT JOIN channel_map m USING (origin) WHERE m.channel IS NULL")[0]
    out.append(_rule("D05", "Every lead source maps to a reporting channel", "error",
                     unmapped == 0, f"{unmapped} unmapped"))

    unknown, empty, cohort_unknown, cohort_n = _one(con, """
        SELECT COUNT(*) FILTER (WHERE origin = 'unknown'), COUNT(*) FILTER (WHERE origin = '(missing)'),
               COUNT(*) FILTER (WHERE in_cohort AND channel = 'Unknown source'), COUNT(*) FILTER (WHERE in_cohort)
        FROM int_lead_outcomes""")
    share = (unknown + empty) / n
    out.append(_rule("D06", "Lead source is captured for at least 95% of leads", "warning",
                     share <= 0.05,
                     f"{unknown:,} 'unknown' + {empty} empty = {share:.1%} of all leads; "
                     f"{cohort_unknown / cohort_n:.1%} of 2018 cohort leads",
                     "Reported together as 'Unknown source'; see the tracking gap in the measurement plan."))

    first_win = cov["deals_first_win"]
    early_leads = _one(con, f"SELECT COUNT(*) FROM stg_leads WHERE first_contact_date < DATE '{cfg.cohort_start}'")[0]
    wins_first_month = _one(con, f"""
        SELECT COUNT(*) FROM stg_deals WHERE date_trunc('month', won_at) = date_trunc('month', TIMESTAMP '{first_win}')""")[0]
    out.append(_rule("D07", "Deals file covers the whole lead period", "warning",
                     str(first_win.date()) <= str(lo),
                     f"first win {first_win.date()} ({wins_first_month} wins that month); first lead {lo}",
                     f"Leads before {cfg.cohort_start} ({early_leads:,}) cannot be scored fairly, "
                     "so the cohort is Jan to May 2018."))

    early_win, worst = _one(con, """
        SELECT COUNT(*) FILTER (WHERE days_to_sign_raw < 0), MIN(days_to_sign_raw) FROM int_lead_outcomes""")
    out.append(_rule("D08", "No deal is won before the lead's first contact", "warning",
                     early_win == 0, f"{early_win} deal(s), earliest {worst:.2f} days",
                     "Counted as signed on day 0."))

    dn, dmql, dseller, dbad = _one(con, """
        SELECT COUNT(*), COUNT(DISTINCT mql_id), COUNT(DISTINCT seller_id), COUNT(*) FILTER (WHERE won_at IS NULL)
        FROM stg_deals""")
    out.append(_rule("D09", "Deals file: expected rows, one deal per lead and per seller, dates parse", "error",
                     dn == exp["deals"] and dmql == dn and dseller == dn and dbad == 0,
                     f"{dn:,} rows; {dmql:,} leads; {dseller:,} sellers; {dbad} unparsed dates"))

    orphans = _one(con, "SELECT COUNT(*) FROM stg_deals d ANTI JOIN stg_leads l USING (mql_id)")[0]
    out.append(_rule("D10", "Every deal links to a lead", "error", orphans == 0, f"{orphans} orphan deals"))

    empty_profile = con.execute("""
        SELECT 'lead_behaviour_profile' AS f, COUNT(*) FILTER (WHERE NULLIF(TRIM(lead_behaviour_profile), '') IS NULL) AS n FROM raw_deals
        UNION ALL SELECT 'has_company', COUNT(*) FILTER (WHERE NULLIF(TRIM(has_company), '') IS NULL) FROM raw_deals
        UNION ALL SELECT 'average_stock', COUNT(*) FILTER (WHERE NULLIF(TRIM(average_stock), '') IS NULL) FROM raw_deals
        UNION ALL SELECT 'declared_monthly_revenue = 0', COUNT(*) FILTER (WHERE TRY_CAST(declared_monthly_revenue AS DOUBLE) = 0) FROM raw_deals
    """).fetchall()
    worst_share = max(v for _, v in empty_profile) / dn
    out.append(_rule("D11", "Seller profile fields are filled in", "warning", worst_share < 0.5,
                     "; ".join(f"{f}: {v / dn:.0%} empty" for f, v in empty_profile),
                     "Profile fields are not used in any metric."))

    on, ouniq, obad = _one(con, """
        SELECT COUNT(*), COUNT(DISTINCT order_id), COUNT(*) FILTER (WHERE purchased_at IS NULL) FROM stg_orders""")
    out.append(_rule("D12", "Orders file: expected rows, unique IDs, timestamps parse", "error",
                     on == exp["orders"] and ouniq == on and obad == 0,
                     f"{on:,} rows; {ouniq:,} unique; {obad} unparsed"))

    statuses = [r[0] for r in con.execute("SELECT DISTINCT order_status FROM stg_orders").fetchall()]
    unknown_status = sorted(set(statuses) - set(KNOWN_ORDER_STATUS))
    excluded = _one(con, f"""SELECT COUNT(*) FROM stg_orders WHERE order_status IN
        ({", ".join("'" + s + "'" for s in cfg.excluded_order_status)})""")[0]
    out.append(_rule("D13", "Order statuses come from the known list", "error", not unknown_status,
                     f"{len(statuses)} statuses; unexpected: {unknown_status or 'none'}; "
                     f"{excluded:,} canceled or unavailable orders are not counted as sales"))

    inn, iuniq, iorphan, ibadprice = _one(con, """
        SELECT COUNT(*), COUNT(DISTINCT (order_id, order_item_id)),
               COUNT(*) FILTER (WHERE order_id NOT IN (SELECT order_id FROM stg_orders)),
               COUNT(*) FILTER (WHERE price IS NULL OR price <= 0)
        FROM stg_order_items""")
    out.append(_rule("D14", "Order items: expected rows, unique keys, linked orders, positive prices", "error",
                     inn == exp["order_items"] and iuniq == inn and iorphan == 0 and ibadprice == 0,
                     f"{inn:,} rows; {iuniq:,} unique keys; {iorphan} orphans; {ibadprice} bad prices"))

    last_day = cov["orders_last_complete_day"]
    tail = _one(con, f"""SELECT COUNT(*) FROM stg_orders WHERE purchased_at >= TIMESTAMP '{cov['orders_complete_until']}'""")[0]
    out.append(_rule("D15", "Order file end date", "info", True,
                     f"complete through {last_day}; {tail} orders after it (file ends {cov['orders_last_timestamp']})",
                     "A seller's 90-day sales window is scored only if it ends by this date."))

    signed, with_orders = _one(con, """
        SELECT COUNT(*), COUNT(*) FILTER (WHERE seller_id IN (SELECT seller_id FROM stg_order_items)) FROM stg_deals""")
    out.append(_rule("D16", "Signed sellers can be found in the order file", "warning", with_orders == signed,
                     f"{with_orders} of {signed} signed sellers have any order",
                     "No order found is not proof of no sales, so activation is a lower bound best used to compare channels."))

    before = _one(con, """
        SELECT COUNT(DISTINCT d.seller_id) FROM stg_deals d
        JOIN int_seller_orders s ON s.seller_id = d.seller_id AND s.purchased_at < d.won_at""")[0]
    out.append(_rule("D17", "No signed seller sold before signing", "error", before == 0, f"{before} sellers"))

    sn, suniq, missing = _one(con, """
        SELECT (SELECT COUNT(*) FROM stg_sellers), (SELECT COUNT(DISTINCT seller_id) FROM stg_sellers),
               (SELECT COUNT(DISTINCT seller_id) FROM stg_order_items WHERE seller_id NOT IN (SELECT seller_id FROM stg_sellers))""")
    out.append(_rule("D18", "Sellers file: unique IDs, and every selling seller is listed", "error",
                     sn == exp["sellers"] and suniq == sn and missing == 0,
                     f"{sn:,} rows; {suniq:,} unique; {missing} sellers missing"))

    incomplete = _one(con, "SELECT COUNT(*) FROM int_lead_outcomes WHERE in_cohort AND NOT sign_window_complete")[0]
    out.append(_rule("D19", "Every cohort lead has a complete sign window", "error", incomplete == 0,
                     f"{cohort_n:,} cohort leads; {incomplete} with an incomplete window"))

    scored, total = _one(con, """
        SELECT COUNT(*) FILTER (WHERE active_window_complete), COUNT(*)
        FROM deal_activation WHERE in_cohort AND signed_in_window""")
    out.append(_rule("D20", "Signed cohort sellers with a complete 90-day sales window", "info", True,
                     f"{scored} of {total} can be scored",
                     "The rest signed too close to the end of the order file."))
    return out


def to_frame(checks: list[Check]) -> pd.DataFrame:
    return pd.DataFrame([asdict(c) for c in checks])
