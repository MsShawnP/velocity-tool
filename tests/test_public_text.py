"""Public text rules: no em or en dashes, retailer labels instead of names,
and a headline that says what it counts. No database needed."""

from __future__ import annotations

import ast
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

import data
import retailer_labels
from constants import PHYSICAL_RETAILERS, THRESHOLD_NOTE

APP = Path(__file__).resolve().parent.parent / "app"
NAMES = ("Walmart", "Costco", "Whole Foods", "Kroger", "Sprouts", "UNFI", "KeHE")


def _docstring_lines(tree):
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                yield first.value.lineno


def text_of(node) -> str:
    if node is None:
        return ""
    if isinstance(node, (list, tuple)):
        return "\n".join(text_of(n) for n in node)
    if isinstance(node, str):
        return node
    return text_of(getattr(node, "children", None))


# Log and exception text in data.py/run.py never reaches the page.
@pytest.mark.parametrize(
    "path",
    [p for p in APP.rglob("*.py") if p.name not in ("data.py", "run.py", "validation.py", "seed_benchmarks.py")],
    ids=lambda p: p.name,
)
def test_no_dashes_in_strings(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docs = set(_docstring_lines(tree))
    bad = [
        (n.lineno, n.value) for n in ast.walk(tree)
        if isinstance(n, ast.Constant) and isinstance(n.value, str)
        and n.lineno not in docs and ("\u2014" in n.value or "\u2013" in n.value)
    ]
    assert bad == []


def test_every_retailer_has_a_label():
    for name in PHYSICAL_RETAILERS:
        assert retailer_labels.label(name) not in NAMES
    assert retailer_labels.label("Regional") == "Regional Group"
    assert retailer_labels.in_sentence("Kroger") == "the conventional grocer"
    assert retailer_labels.store_label("RET-KROGER-S0021") == "S0021"
    assert retailer_labels.label("Acme Foods") == "Acme Foods"


def _raw(name):
    return getattr(data, name).__wrapped__


def test_portfolio_text():
    from decisions import portfolio_health as ph

    with (
        patch("data.get_shelf_defense_data", _raw("get_shelf_defense_data")),
        patch("data.get_rationalization_data", _raw("get_rationalization_data")),
        patch.object(ph, "get_portfolio_summary", _raw("get_portfolio_summary")),
        patch.object(ph, "get_shelf_risk_by_retailer", _raw("get_shelf_risk_by_retailer")),
    ):
        risk = data.get_shelf_risk_by_retailer.__wrapped__()
        text = text_of(ph.layout())
    assert "28 of 50 SKUs are below a threshold at one or more retailers." in text
    assert "National mass retailer 14 of 50" in text
    assert "$11,864 a week at wholesale" in text
    assert "last 8 weeks" in text and "13-week average" in text
    assert THRESHOLD_NOTE in text
    assert "Category Avg" not in text
    assert not any(n in text for n in NAMES)
    assert sum(n for _, n, _ in risk["counts"]) == 52


def _pitch(builder):
    import pitch_export as pe

    with (
        patch.object(pe, "get_latest_week", lambda: "2025-12-27"),
        patch.object(pe, "get_shelf_defense_data", _raw("get_shelf_defense_data")),
        patch.object(pe, "get_production_data", _raw("get_production_data")),
        patch.object(pe, "get_rationalization_data", _raw("get_rationalization_data")),
        patch.object(pe, "get_launch_data", _raw("get_launch_data")),
    ):
        return getattr(pe, builder)("Walmart", None, 2.5)


def test_pitch_excel_uses_labels_and_says_synthetic():
    info = _pitch("build_pitch_excel")
    assert info["filename"] == "cinderhaven_pitch_national_mass_retailer_all.xlsx"
    sheets = pd.read_excel(BytesIO(info["content"]), sheet_name=None, header=None)
    text = "\n".join(df.to_csv() for df in sheets.values())
    assert "National mass retailer" in text and "synthetic" in text
    assert not any(n in text for n in NAMES)
    assert "\u2014" not in text and "\u2013" not in text


def test_pitch_pdf_builds_with_label_file_name():
    info = _pitch("build_pitch_pdf")
    assert info["filename"] == "cinderhaven_pitch_national_mass_retailer_all.pdf"
    assert bytes(info["content"]).startswith(b"%PDF")
