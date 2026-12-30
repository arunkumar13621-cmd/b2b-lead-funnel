"""SQL model rules, checked on the hand-made fixture where every answer is known."""
from datetime import date

import pandas as pd
import pytest

from conftest import hx
from funnel.models import last_complete_order_day


def lead(con, name):
    return con.execute("SELECT * FROM int_lead_outcomes WHERE mql_id = ?", [hx(name)]).df().iloc[0]


def deal(con, name):
    return con.execute("SELECT * FROM deal_activation WHERE mql_id = ?", [hx(name)]).df().iloc[0]


def test_lead_without_a_deal_is_not_signed(fixture_db):
    con, _ = fixture_db
    row = lead(con, "L4")
    assert not row.signed_ever
    assert not row.signed_in_window
    assert pd.isna(row.days_to_sign)


def test_day_90_counts_and_one_second_later_does_not(fixture_db):
    con, _ = fixture_db
    assert lead(con, "L2").signed_in_window
    late = lead(con, "L3")
    assert late.signed_ever and not late.signed_in_window


def test_win_logged_before_first_contact_counts_as_day_zero(fixture_db):
    con, _ = fixture_db
    row = lead(con, "L6")
    assert row.days_to_sign_raw == pytest.approx(-0.5)
    assert row.days_to_sign == 0
    assert row.signed_in_window


def test_missing_source_is_reported_as_unknown(fixture_db):
    con, _ = fixture_db
    row = lead(con, "L5")
    assert row.origin == "(missing)"
    assert row.channel == "Unknown source"


def test_cohort_excludes_leads_before_2018(fixture_db):
    con, _ = fixture_db
    assert not lead(con, "L7").in_cohort
    assert lead(con, "L1").in_cohort


def test_order_file_end_is_found_from_volume(fixture_db):
    _, cov = fixture_db
    assert cov["orders_last_complete_day"] == date(2018, 7, 31)


def test_last_complete_day_ignores_a_one_day_dip():
    days = pd.date_range("2018-01-01", periods=80, freq="D")
    counts = pd.Series(100, index=days)
    counts.iloc[30] = 10            # one quiet day, then back to normal
    counts.iloc[70:] = [5, 0, 0, 3, 0, 0, 0, 1, 0, 0]
    assert last_complete_order_day(counts, 0.5, 28) == days[69].date()


def test_sale_on_day_90_after_signing_counts(fixture_db):
    con, _ = fixture_db
    row = deal(con, "L2")
    assert row.active_in_window and row.orders_in_window == 1


def test_canceled_orders_are_not_sales(fixture_db):
    con, _ = fixture_db
    row = deal(con, "L6")
    assert not row.active_in_window
    assert pd.isna(row.first_sale_at)


def test_sales_after_the_window_are_left_out(fixture_db):
    con, _ = fixture_db
    row = deal(con, "L1")
    assert row.orders_in_window == 1
    assert row.sales_in_window == pytest.approx(100.0)


def test_late_signers_are_not_scored_for_sales(fixture_db):
    con, _ = fixture_db
    assert not deal(con, "L8").active_window_complete
    assert deal(con, "L1").active_window_complete


def test_channel_mart_adds_up(fixture_db):
    con, _ = fixture_db
    leads, signed = con.execute("SELECT SUM(leads), SUM(signed_in_window) FROM mart_channel").fetchone()
    assert leads == 8                       # all but L7, which is before the cohort
    assert signed == 4                      # L1, L2, L6 and L8
    scored, active = con.execute("SELECT SUM(deals_scored), SUM(active_sellers) FROM mart_channel").fetchone()
    assert (scored, active) == (3, 2)       # L1, L2, L6 scored; L1 and L2 sold


def test_every_lead_appears_once(fixture_db):
    con, _ = fixture_db
    n, unique = con.execute("SELECT COUNT(*), COUNT(DISTINCT mql_id) FROM int_lead_outcomes").fetchone()
    assert n == unique == 9
