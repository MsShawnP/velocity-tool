"""Database errors go to the server log, never the page.

psycopg2 messages carry SQL, host, port, user and database names. A crafted
POST to /_dash-update-component (a list where a retailer name belongs) used
to print them on the page."""
from __future__ import annotations

import logging
import re
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import psycopg2

APP = Path(__file__).resolve().parent.parent / "app"
LEAK = "host=db-internal.example port=5432 user=app_rw"


def test_no_exception_text_in_page_strings():
    """Every place that once put {exc} on a page; prod_guard is CLI-only."""
    offenders = []
    for p in APP.rglob("*.py"):
        if p.name == "prod_guard.py":
            continue
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"\{exc\}|\{e\}|str\(exc\)|str\(e\)", line):
                offenders.append(f"{p.relative_to(APP)}:{i}")
    assert not offenders, offenders


def test_production_error_card_hides_db_details_and_logs_them(caplog):
    from decisions import production

    with (
        patch.object(production, "get_latest_week", return_value="2025-12-27"),
        patch.object(production, "get_production_data", side_effect=psycopg2.OperationalError(LEAK)),
        patch.object(production, "get_weekly_total_units", return_value=pd.DataFrame()),
        caplog.at_level(logging.ERROR),
    ):
        page = str(production.layout("All Retailers", None))
    assert "query failed" in page
    assert "db-internal" not in page
    assert "db-internal" in caplog.text


def test_validation_failure_message_is_fixed_and_logged(caplog):
    import validation

    with caplog.at_level(logging.ERROR):
        msg = validation._failed(psycopg2.OperationalError(LEAK))
    assert "db-internal" not in msg
    assert "db-internal" in caplog.text
