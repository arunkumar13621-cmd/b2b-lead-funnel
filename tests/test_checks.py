"""Each error-level check must catch the problem it is written for."""
import pytest

from conftest import hx, write_fixture
from funnel.checks import run_checks, to_frame
from funnel.models import build
from funnel.pipeline import ChecksFailed, run


def statuses(cfg):
    con, cov = build(cfg)
    return to_frame(run_checks(con, cfg, cov)).set_index("id").status


def test_clean_fixture_has_no_failures(fixture_cfg):
    assert not (statuses(fixture_cfg) == "fail").any()


def test_duplicate_lead_fails(tmp_path):
    cfg = write_fixture(tmp_path, mutate=lambda t: t["leads"].append(list(t["leads"][0])))
    cfg = cfg.with_(expected_rows={**cfg.expected_rows, "leads": cfg.expected_rows["leads"]})
    assert statuses(cfg)["D02"] == "fail"


def test_deal_without_a_lead_fails(tmp_path):
    def orphan(t):
        row = list(t["deals"][0])
        row[0], row[1] = hx("NO_LEAD"), hx("S_NEW")
        t["deals"].append(row)
    cfg = write_fixture(tmp_path, mutate=orphan)
    assert statuses(cfg)["D10"] == "fail"


def test_unknown_order_status_fails(tmp_path):
    def odd_status(t):
        t["orders"][0][2] = "lost_in_mail"
    cfg = write_fixture(tmp_path, mutate=odd_status)
    assert statuses(cfg)["D13"] == "fail"


def test_sale_before_signing_fails(tmp_path):
    def early_sale(t):
        t["orders"][0][3] = "2018-01-15 10:00:00"     # S1 signed on Jan 20
    cfg = write_fixture(tmp_path, mutate=early_sale)
    assert statuses(cfg)["D17"] == "fail"


def test_deals_file_ending_too_early_fails(tmp_path):
    # Without the last win the deals file stops before the May leads' 90-day windows end.
    cfg = write_fixture(tmp_path, mutate=lambda t: t["deals"].pop())
    assert statuses(cfg)["D19"] == "fail"


def test_unparseable_date_fails(tmp_path):
    def bad_date(t):
        t["leads"][0][1] = "2018-13-45"
    cfg = write_fixture(tmp_path, mutate=bad_date)
    assert statuses(cfg)["D03"] == "fail"


def test_pipeline_stops_on_a_failed_check(tmp_path):
    cfg = write_fixture(tmp_path, mutate=lambda t: t["orders"][0].__setitem__(2, "lost_in_mail"))
    with pytest.raises(ChecksFailed):
        run(cfg, write=False)


def test_real_data_checks(real):
    st = real["checks"].set_index("id").status
    assert not (st == "fail").any()
    assert sorted(st[st == "warn"].index) == ["D06", "D07", "D08", "D11", "D16"]
