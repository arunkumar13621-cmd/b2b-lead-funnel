"""The headline numbers on the real data, and the files the run writes."""
import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from funnel.config import ROOT, Config
from funnel.pipeline import run


def test_data_files_match_the_manifest():
    manifest = json.loads((ROOT / "data" / "MANIFEST.json").read_text())
    for name, info in manifest["files"].items():
        digest = hashlib.sha256((ROOT / "data" / "raw" / name).read_bytes()).hexdigest()
        assert digest == info["sha256"], name


def test_headline_numbers(real):
    ov = real["summary"]["overall"]
    assert ov["cohort_leads"] == 5998
    assert ov["signed_in_window"] == 678
    assert (ov["deals_scored"], ov["active_sellers"]) == (612, 267)
    assert ov["active_per_1000"] == pytest.approx(1000 * ov["signed_rate"] * ov["active_rate"])


def test_channel_rows_add_up_to_the_total(real):
    ch, ov = real["tables"]["channels"], real["summary"]["overall"]
    assert ch.leads.sum() == ov["cohort_leads"]
    assert ch.signed_in_window.sum() == ov["signed_in_window"]
    assert ch.active_sellers.sum() == ov["active_sellers"]


def test_social_and_email_sign_less_than_organic_search(real):
    ch = real["tables"]["channels"].set_index("channel")
    for name in ("Social", "Email"):
        assert ch.at[name, "signed_rate_hi"] < ch.at["Organic search", "signed_rate_lo"]
        assert ch.at[name, "signed_p_holm"] < 0.001


def test_paid_search_gap_is_reported_honestly(real):
    ch = real["tables"]["channels"].set_index("channel")
    assert ch.at["Paid search", "active_p_vs_organic"] < 0.05     # looks real alone
    assert ch.at["Paid search", "active_p_holm"] > 0.05           # not firm after adjusting


def test_only_may_2018_is_outside_the_limits(real):
    signals = real["summary"]["monthly"]["signals"]
    assert [s["contact_month"] for s in signals] == ["2018-05"]
    assert signals[0]["signal"] == "below limit"


def test_mix_decomposition_adds_up(real):
    mix = real["summary"]["mix"]
    assert mix["mix_effect"] + mix["within_channel_effect"] == pytest.approx(mix["actual_rate"] - mix["baseline_rate"])
    assert abs(mix["within_channel_effect"]) > abs(mix["mix_effect"])


def test_biggest_pages_win_within_the_same_source(real):
    bp = real["summary"]["biggest_pages"]
    assert bp["mh_odds_ratio"] > 2
    assert bp["mh_p"] < 1e-6


def test_landing_page_verdicts(real):
    lp = real["summary"]["landing_pages"]
    assert (lp["pages_shown"], lp["clearly_above"], lp["clearly_below"]) == (28, 3, 11)
    pages = real["tables"]["landing_pages"]
    assert (pages.interval_lo <= pages.adjusted_rate).all() and (pages.adjusted_rate <= pages.interval_hi).all()


def test_pre_cohort_months_are_not_scored(real):
    monthly = real["tables"]["monthly"]
    early = monthly[~monthly.in_cohort]
    assert (early.signal == "not scored").all()
    assert real["summary"]["naive"]["months_with_zero_signed"] == 5


def test_charts_are_valid_svg(real):
    for name, svg in real["charts"].items():
        root = ET.fromstring(svg)
        assert root.tag.endswith("svg"), name
        assert svg.count('class="tip"') >= 5, name


def test_run_writes_every_output(tmp_path):
    cfg = Config().with_(results_dir=tmp_path)
    run(cfg, write=True)
    for name in ("summary.json", "dashboard.html", "data_checks.csv", "channels.csv", "monthly.csv",
                 "landing_pages.csv", "ab_test_sizes.csv", "time_to_sign.csv"):
        assert (tmp_path / name).stat().st_size > 0, name
    html = (tmp_path / "dashboard.html").read_text()
    assert html.count("<svg") == 5
    assert 'id="tip"' in html
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["checks"].get("fail", 0) == 0


def test_metric_dictionary_is_complete():
    import yaml
    metrics = yaml.safe_load((ROOT / "metrics" / "metrics.yml").read_text())["metrics"]
    ids = [m["id"] for m in metrics]
    assert len(ids) == len(set(ids)) == 7
    for m in metrics:
        for field in ("name", "definition", "population", "unit", "source_table", "how_to_read", "watch_out_for"):
            assert str(m.get(field, "")).strip(), (m["id"], field)
