"""No real retailer or distributor name may reach the browser, even hidden.

Page text was clean while dropdown values, a Promo store and a Data Quality
message still carried the names.
"""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest
from plotly.utils import PlotlyJSONEncoder

import data
from constants import ALL_PHYSICAL_OR_AGG
from retailer_labels import _NAMES, code, options, real, scrub

REAL = sorted(n for n in _NAMES if not n.startswith("Regional"))


def found(thing) -> list[str]:
    text = thing if isinstance(thing, str) else json.dumps(thing, cls=PlotlyJSONEncoder)
    return [n for n in REAL if n in text]


def test_the_list_of_real_names_is_complete():
    assert REAL == ["Costco", "DPI Northwest", "KeHE", "Kroger", "Sprouts",
                    "UNFI", "Walmart", "Whole Foods"]


@pytest.mark.parametrize("name", ALL_PHYSICAL_OR_AGG)
def test_code_hides_the_name_and_comes_back(name):
    assert not found(code(name))
    assert real(code(name)) == name


def test_codes_do_not_collide():
    codes = [code(n) for n in ALL_PHYSICAL_OR_AGG]
    assert len(set(codes)) == len(codes)


def test_dropdown_options_hide_names():
    assert not found(options(["All Retailers", *ALL_PHYSICAL_OR_AGG]))


def test_first_page_load_has_no_names():
    import layout

    skus = [("CHP-AS-001", "Smoky Chipotle BBQ Sauce")]
    with (
        patch.object(layout, "get_skus_for_line", return_value=skus),
        patch.object(layout, "get_product_lines", return_value=["Artisan Sauces"]),
    ):
        page = json.dumps(layout.create_layout(), cls=PlotlyJSONEncoder)
    for menu in ("shelf", "prod", "promo", "expansion", "pruning", "rat", "pricing", "pitch"):
        assert f'"{menu}-retailer"' in page  # the real page, not an error
    assert not found(page)


def test_scrub():
    assert not found(scrub("missing from DB: ['DTC', 'UNFI', 'Walmart']"))
    assert scrub("6 retailers found") == "6 retailers found"


@pytest.mark.parametrize("retailer", ALL_PHYSICAL_OR_AGG)
def test_promo_hidden_data_has_no_names(retailer):
    from decisions import promo_roi

    result = data.get_promo_roi_data.__wrapped__(retailer, None)
    with patch.object(promo_roi, "get_promo_roi_data", return_value=result):
        page = json.dumps(promo_roi.layout(retailer, None), cls=PlotlyJSONEncoder)
    if not result[0].empty:
        assert "promo-roi-raw-data" in page  # the real page, not an error card
    assert "query failed" not in page
    assert not found(page)


def test_data_quality_has_no_names():
    from decisions import data_quality

    details = [{"check": "Retailer Names", "status": "Fail",
                "detail": "missing from DB: ['DTC', 'UNFI', 'Kroger']"}]
    summary = {
        "checks_passed": 12, "checks_total": 13, "check_details": details,
        "table_stats": [{"table": "Stores", "description": "Store dimension",
                         "rows": 640, "status": "Pass"}],
        "min_date": "2023-01-07", "max_date": "2025-12-27", "n_weeks": 156,
        "n_skus": 50, "n_stores": 640, "n_retailers": 6,
        "null_scans": 0, "zero_scans": 0, "total_scans": 1323569,
    }
    with patch.object(data_quality, "get_data_quality_summary", return_value=summary):
        page = json.dumps(data_quality.layout(), cls=PlotlyJSONEncoder)
    assert "missing from DB" in page  # the real page, not an error card
    assert not found(page)
