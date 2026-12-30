"""Shared fixtures: a tiny hand-made funnel with known answers, and the real-data run."""
from __future__ import annotations

import csv
import hashlib
from datetime import date, timedelta
from pathlib import Path

import pytest

from funnel.config import Config
from funnel.models import build


def hx(name: str) -> str:
    return hashlib.md5(name.encode()).hexdigest()


LEADS = [
    # name, first contact, page, origin
    ("L1", "2018-01-10", "P1", "organic_search"),
    ("L2", "2018-01-15", "P1", "paid_search"),
    ("L3", "2018-01-15", "P2", "paid_search"),
    ("L4", "2018-02-01", "P2", "social"),
    ("L5", "2018-02-01", "P2", ""),
    ("L6", "2018-03-01", "P1", "organic_search"),
    ("L7", "2017-12-20", "P1", "organic_search"),
    ("L8", "2018-05-20", "P2", "organic_search"),
    ("L9", "2018-03-10", "P2", "organic_search"),
]
DEALS = [
    # lead, seller, won timestamp
    ("L1", "S1", "2018-01-20 00:00:00"),   # 10 days
    ("L2", "S2", "2018-04-15 00:00:00"),   # exactly 90 days
    ("L3", "S3", "2018-04-15 00:00:01"),   # just over 90 days
    ("L6", "S6", "2018-02-28 12:00:00"),   # logged half a day before first contact
    ("L7", "S7", "2018-01-05 00:00:00"),   # lead before the cohort
    ("L8", "S8", "2018-06-10 00:00:00"),   # signed too late for a full 90-day sales window
    ("L9", "S9", "2018-10-01 00:00:00"),   # late win: keeps the deals file open past every cohort window
]
SALES = [
    # seller, purchase timestamp, status, price
    ("S1", "2018-02-01 10:00:00", "delivered", 100.0),
    ("S1", "2018-06-01 10:00:00", "delivered", 50.0),     # after the 90-day window
    ("S2", "2018-07-14 00:00:00", "delivered", 70.0),     # exactly 90 days after signing
    ("S6", "2018-03-15 10:00:00", "canceled", 80.0),      # never became a sale
    ("S8", "2018-06-15 10:00:00", "shipped", 40.0),
]
FILLER_START, FILLER_END = date(2018, 1, 1), date(2018, 7, 31)   # steady volume, then the file thins out
LATE_ORDERS = [date(2018, 8, 20), date(2018, 9, 15)]


def write_fixture(folder: Path, mutate=None) -> Config:
    """Write the fixture CSVs. `mutate(tables)` can change rows before writing."""
    folder.mkdir(parents=True, exist_ok=True)
    tables = {
        "leads": [[hx(n), d, hx(p), o] for n, d, p, o in LEADS],
        "deals": [[hx(l), hx(s), hx("sdr"), hx("sr"), w, "pet", "online_medium", "cat", "", "", "", "reseller", "", "0.0"]
                  for l, s, w in DEALS],
        "orders": [], "items": [],
        "sellers": [[hx(s), "01000", "sao paulo", "SP"] for s in ["S1", "S2", "S3", "S6", "S7", "S8", "S9", "FILLER"]],
    }
    k = 0
    for seller, ts, status, price in SALES:
        k += 1
        oid = hx(f"O{k}")
        tables["orders"].append([oid, hx(f"C{k}"), status, ts])
        tables["items"].append([oid, "1", hx("prod"), hx(seller), ts, f"{price:.2f}", "10.00"])
    day = FILLER_START
    while day <= FILLER_END:
        for j in range(3):
            k += 1
            oid = hx(f"O{k}")
            tables["orders"].append([oid, hx(f"C{k}"), "delivered", f"{day} 12:0{j}:00"])
            tables["items"].append([oid, "1", hx("prod"), hx("FILLER"), f"{day}", "20.00", "5.00"])
        day += timedelta(days=1)
    for d in LATE_ORDERS:
        k += 1
        oid = hx(f"O{k}")
        tables["orders"].append([oid, hx(f"C{k}"), "delivered", f"{d} 09:00:00"])
        tables["items"].append([oid, "1", hx("prod"), hx("FILLER"), f"{d}", "20.00", "5.00"])
    if mutate:
        mutate(tables)
    heads = {
        "olist_marketing_qualified_leads_dataset.csv": (["mql_id", "first_contact_date", "landing_page_id", "origin"], "leads"),
        "olist_closed_deals_dataset.csv": (["mql_id", "seller_id", "sdr_id", "sr_id", "won_date", "business_segment",
                                            "lead_type", "lead_behaviour_profile", "has_company", "has_gtin",
                                            "average_stock", "business_type", "declared_product_catalog_size",
                                            "declared_monthly_revenue"], "deals"),
        "olist_orders_dataset.csv": (["order_id", "customer_id", "order_status", "order_purchase_timestamp"], "orders"),
        "olist_order_items_dataset.csv": (["order_id", "order_item_id", "product_id", "seller_id",
                                           "shipping_limit_date", "price", "freight_value"], "items"),
        "olist_sellers_dataset.csv": (["seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"], "sellers"),
    }
    for fname, (head, key) in heads.items():
        with (folder / fname).open("w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(head)
            w.writerows(tables[key])
    return Config().with_(
        raw_dir=folder, results_dir=folder / "results",
        expected_rows={"leads": len(tables["leads"]), "deals": len(tables["deals"]), "orders": len(tables["orders"]),
                       "order_items": len(tables["items"]), "sellers": len(tables["sellers"])},
        bootstrap_draws=500)


@pytest.fixture(scope="session")
def fixture_cfg(tmp_path_factory) -> Config:
    return write_fixture(tmp_path_factory.mktemp("fixture"))


@pytest.fixture(scope="session")
def fixture_db(fixture_cfg):
    con, cov = build(fixture_cfg)
    return con, cov


@pytest.fixture(scope="session")
def real():
    """The full pipeline on the real data, without writing files."""
    from funnel.pipeline import run
    return run(Config(), write=False)
