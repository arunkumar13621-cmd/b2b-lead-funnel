"""Build the DuckDB tables from the SQL files in sql/."""
from __future__ import annotations

from datetime import date, timedelta
from string import Template

import duckdb
import pandas as pd

from .config import CHANNELS, Config

SQL_AFTER_STAGING = ("02_lead_outcomes.sql", "03_seller_activation.sql", "04_marts.sql")


def _quote(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def channel_rows() -> str:
    return ", ".join(f"({_quote(o)}, {_quote(c)}, {n})" for o, c, n in CHANNELS)


def _render(cfg: Config, name: str, params: dict) -> str:
    return Template((cfg.sql_dir / name).read_text()).substitute(params)


def last_complete_order_day(daily: pd.Series, ratio: float, trailing: int) -> date:
    """Last day before the order file thins out for good.

    `daily` holds order counts for every calendar day (zeros filled in). The
    drop day is the first day whose count, and every count after it, is below
    `ratio` times the median of the `trailing` days before it.
    """
    reference = daily.rolling(trailing).median().shift(1)
    values = daily.to_numpy()
    for i, (day, count) in enumerate(daily.items()):
        ref = reference.iloc[i]
        if pd.isna(ref) or ref <= 0:
            continue
        limit = ratio * ref
        if count < limit and values[i:].max() < limit:
            return (day - pd.Timedelta(days=1)).date()
    return daily.index.max().date()


def coverage(con: duckdb.DuckDBPyConnection, cfg: Config) -> dict:
    """How far each source file can be trusted, worked out from the data."""
    first_win, last_win = con.execute("SELECT MIN(won_at), MAX(won_at) FROM stg_deals").fetchone()
    daily = con.execute(
        "SELECT CAST(purchased_at AS DATE) AS day, COUNT(*) AS n FROM stg_orders "
        "WHERE purchased_at IS NOT NULL GROUP BY day ORDER BY day"
    ).df()
    series = daily.set_index(pd.to_datetime(daily["day"]))["n"].asfreq("D", fill_value=0)
    last_order_day = last_complete_order_day(series, cfg.order_drop_ratio, cfg.order_trailing_days)
    return {
        "deals_first_win": first_win,
        "deals_last_win": last_win,
        "deals_complete_until": last_win.date() + timedelta(days=1),
        "orders_last_complete_day": last_order_day,
        "orders_complete_until": last_order_day + timedelta(days=1),
        "orders_last_timestamp": con.execute("SELECT MAX(purchased_at) FROM stg_orders").fetchone()[0],
    }


def build(cfg: Config, con: duckdb.DuckDBPyConnection | None = None):
    """Run every SQL model. Returns the connection and the coverage dates."""
    con = con or duckdb.connect()
    params = {"raw_dir": cfg.raw_dir.as_posix(), "channel_rows": channel_rows()}
    con.execute(_render(cfg, "01_staging.sql", params))
    cov = coverage(con, cfg)
    params.update({
        "cohort_start": cfg.cohort_start.isoformat(),
        "cohort_end": cfg.cohort_end.isoformat(),
        "sign_window": int(cfg.sign_window_days),
        "active_window": int(cfg.active_window_days),
        "deals_complete_until": cov["deals_complete_until"].isoformat(),
        "orders_complete_until": cov["orders_complete_until"].isoformat(),
        "excluded_status": ", ".join(_quote(s) for s in cfg.excluded_order_status),
    })
    for name in SQL_AFTER_STAGING:
        con.execute(_render(cfg, name, params))
    return con, cov
