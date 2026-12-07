"""Every query that takes a product line must bind its parameters.

psycopg2 fills placeholders the way Python's % operator does, so a stray
percent sign in the SQL, even inside a comment, breaks the query. That is how
Production crashed for every product line. No database needed.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

import data
from calcs import sum_cases

LINES = data._load_baked_json("product_lines")
VIEWS = {
    "get_production_data": lambda line: ("Walmart", line),
    "get_shelf_defense_data": lambda line: ("Walmart", line),
    "get_pruning_data": lambda line: ("Walmart", line),
    "get_rationalization_data": lambda line: ("Walmart", line),
    "get_pricing_data": lambda line: ("Walmart", None, line),
}


class Bound(Exception):
    """Raised once the SQL and its parameters have been bound."""


def _bind(sql, con, params=None, **kw):
    sql % tuple(f"'{p}'" for p in params or ())
    raise Bound


def test_there_are_five_product_lines():
    assert len(LINES) == 5


@pytest.mark.parametrize("line", LINES)
@pytest.mark.parametrize("view", VIEWS)
def test_product_line_query_binds(view, line):
    fn = getattr(data, view).__wrapped__
    with (
        patch("data.get_conn", MagicMock()),
        patch("data.get_latest_week", return_value="2025-12-27"),
        patch("data.pd.read_sql", _bind),
        pytest.raises(Bound),
    ):
        fn(*VIEWS[view](line))


@pytest.mark.parametrize("line", LINES)
def test_production_shows_only_the_chosen_line(line):
    rows = data._load_baked_df("production__all_retailers")
    raw = rows[["sku", "product_name", "product_line", "case_pack_qty", "doors",
                "phys_v_recent", "phys_v_prior", "sum_recent",
                "sum_ly_current", "sum_ly_forward"]]
    with (
        patch("data.get_conn", MagicMock()),
        patch("data.get_latest_week", return_value="2025-12-27"),
        patch("data.pd.read_sql", lambda *a, **k: raw.copy()),
    ):
        out = data.get_production_data.__wrapped__("All Retailers", line)
    assert set(out["product_line"]) == {line}


def test_saved_forecast_matches_todays_formula():
    """The saved file once carried an older formula's forecast."""
    rows = data._load_baked_df("production__all_retailers")
    fresh, _ = data.apply_production_calcs(rows)
    total = sum_cases(fresh["forecast_4w_cases"])
    assert total == sum_cases(rows["forecast_4w_cases"]) == 20307
    assert data._load_baked_json("portfolio_summary")["forecast_4w_cases"] == total


@pytest.mark.parametrize("line", [None, *LINES])
def test_production_page_renders(line):
    """The whole page, not just its query: a helper name clash once broke it."""
    from decisions import production

    rows = data._load_baked_df("production__all_retailers")
    if line:
        rows = rows[rows["product_line"] == line].reset_index(drop=True)
    with (
        patch.object(production, "get_latest_week", return_value="2025-12-27"),
        patch.object(production, "get_production_data", return_value=rows),
        patch.object(production, "get_weekly_total_units", return_value=pd.DataFrame()),
    ):
        page = str(production.layout("All Retailers", line))
    assert "query failed" not in page
    assert f"{sum_cases(rows['forecast_4w_cases']):,} cases" in page


def test_weekly_demand_cards_round_not_truncate():
    """Weekly demand cards round like the 4-week card beside them.
    int() once dropped the decimals: 8,134.87 cases showed as 8,134."""
    from decisions import production

    rows = data._load_baked_df("production__all_retailers")
    with (
        patch.object(production, "get_latest_week", return_value="2025-12-27"),
        patch.object(production, "get_production_data", return_value=rows),
        patch.object(production, "get_weekly_total_units", return_value=pd.DataFrame()),
    ):
        page = str(production.layout("All Retailers", None))
    assert f"'{sum_cases(rows['weekly_cases']):,}'" in page
    assert f"'{sum_cases(rows['weekly_units']):,}'" in page
