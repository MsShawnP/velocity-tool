"""get_category_benchmark: an empty baked file falls through to the live query; a non-empty one is served.

The baked category_benchmark__*.json files were baked empty, before the benchmark table existed in
production, and served ahead of the table the deploy now seeds (DECISIONS 2026-11-30). The live
query's connection is faked: reaching it is what these tests observe.
"""
from __future__ import annotations

import pandas as pd
import pytest

import data


class LiveQueryReached(Exception):
    pass


@pytest.fixture
def baked_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "_BAKED_DIR", tmp_path)
    monkeypatch.setattr(data, "get_latest_week", lambda: "2025-12-27")

    def _live(*a, **k):
        raise LiveQueryReached

    monkeypatch.setattr(data, "get_conn", _live)
    return tmp_path


def _bake(path, df):
    (path / "category_benchmark__walmart.json").write_text(df.to_json(orient="split"), encoding="utf-8")


def test_an_empty_bake_falls_through_to_the_live_query(baked_dir):
    _bake(baked_dir, pd.DataFrame(columns=["product_line", "cinderhaven_avg"]))
    with pytest.raises(LiveQueryReached):
        data.get_category_benchmark.uncached("Walmart", None)


def test_a_non_empty_bake_is_served_without_the_database(baked_dir):
    _bake(baked_dir, pd.DataFrame({"product_line": ["Sauces"], "cinderhaven_avg": [12.5],
                                   "category_avg": [11.0], "vs_category_pct": [13.6]}))
    got = data.get_category_benchmark.uncached("Walmart", None)
    assert list(got["product_line"]) == ["Sauces"]


def test_no_bake_at_all_uses_the_live_query(baked_dir):
    with pytest.raises(LiveQueryReached):
        data.get_category_benchmark.uncached("Walmart", None)


def test_the_bake_script_never_reads_the_files_it_rebakes():
    from pathlib import Path
    text = (Path(__file__).resolve().parent.parent / "scripts" / "bake_views.py").read_text(encoding="utf-8")
    assert '_data._BAKED_DIR = OUT.parent / "__no_baked_views__"' in text
    assert text.index("_data._BAKED_DIR") < text.index("def bake(")
