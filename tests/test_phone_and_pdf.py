"""Regressions found by phone screenshots: PDF download, blank tabs, dead charts."""

from __future__ import annotations

from unittest.mock import patch

import pandas as pd
import plotly.graph_objects as go
from dash import dcc

import pitch_export
from charts import apply_hbar_layout, graph_style
from components import make_grid


def test_pdf_is_real_bytes_so_the_download_accepts_it():
    shelf = pd.DataFrame({"status": ["Safe"], "sku": ["A"]})
    empty = pd.DataFrame()
    gathered = {
        "shelf": shelf, "production": empty, "rationalization": empty,
        "launch": empty, "latest_week": "2025-12-27", "latest": "2025-12-27",
    }
    with (
        patch.object(pitch_export, "_gather", return_value=gathered),
        patch.object(pitch_export, "_display_shelf", return_value=shelf),
    ):
        info = pitch_export.build_pitch_pdf("Walmart", None, 2.5)
    assert type(info["content"]) is bytes
    assert dcc.send_bytes(info["content"], info["filename"])["base64"]


def test_every_graph_carries_a_phone_height():
    fig = go.Figure(go.Bar(x=[1, 2], y=["a", "b"], orientation="h", text=["1", "2"]))
    apply_hbar_layout(fig, labels=["a", "b"], height=440)
    style = graph_style(fig)
    assert style["--chart-height"] == "440px"
    assert int(style["--chart-min-width"][:-2]) <= 335


def test_long_grid_gets_a_scroll_class():
    assert "grid-scroll" in make_grid(pd.DataFrame({"a": range(101)})).className
    assert "grid-scroll" not in make_grid(pd.DataFrame({"a": range(100)})).className


def test_no_view_uses_the_tabs_that_lose_their_names():
    from pathlib import Path

    app = Path(__file__).parent.parent / "app"
    assert not [f.name for f in app.rglob("*.py") if "dbc.Tab" in f.read_text(encoding="utf-8")]
