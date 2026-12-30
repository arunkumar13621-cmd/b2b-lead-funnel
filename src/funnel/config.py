"""Settings for the lead funnel measurement.

Every number that changes a result lives here, so a reader can see the
choices in one place and a test can override them.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Config:
    raw_dir: Path = ROOT / "data" / "raw"
    sql_dir: Path = ROOT / "sql"
    results_dir: Path = ROOT / "results"

    # Leads are scored only when the deals file covers their whole sign window.
    # The deals file has no win before 2017-12-05, so the cohort starts with the
    # first full month after that (see data check D07).
    cohort_start: date = date(2018, 1, 1)
    cohort_end: date = date(2018, 5, 31)
    # Months used as the baseline for the monthly control chart.
    baseline_end: date = date(2018, 4, 30)

    sign_window_days: int = 90      # first contact -> signed deal
    active_window_days: int = 90    # signed deal -> first sale on the marketplace

    # The order file thins out at the end. The last complete day is the day
    # before daily orders drop below this share of their trailing median and
    # never recover.
    order_drop_ratio: float = 0.5
    order_trailing_days: int = 28

    # Orders in these states never became a sale.
    excluded_order_status: tuple[str, ...] = ("canceled", "unavailable")

    min_page_leads: int = 30        # landing pages shown individually
    top_pages: int = 2              # "biggest pages" = the 2 pages with the most leads
    credible_level: float = 0.90    # landing page intervals
    seed: int = 7
    bootstrap_draws: int = 4000

    expected_rows: dict = field(default_factory=lambda: {
        "leads": 8000, "deals": 842, "orders": 99441, "order_items": 112650, "sellers": 3095,
    })

    def with_(self, **changes) -> "Config":
        return replace(self, **changes)


# Raw origin value -> reporting channel. "unknown" and empty both mean the
# source was not captured, so they are reported together.
CHANNELS: list[tuple[str, str, int]] = [
    ("organic_search", "Organic search", 1),
    ("paid_search", "Paid search", 2),
    ("social", "Social", 3),
    ("unknown", "Unknown source", 4),
    ("(missing)", "Unknown source", 4),
    ("direct_traffic", "Direct traffic", 5),
    ("email", "Email", 6),
    ("referral", "Referral", 7),
    ("display", "Display and other", 8),
    ("other", "Display and other", 8),
    ("other_publicities", "Display and other", 8),
]

REFERENCE_CHANNEL = "Organic search"
