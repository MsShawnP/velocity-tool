"""The deploy step restores the category benchmark: fly.toml's release_command, run as Fly runs it.

Needs a Postgres it may create a database and a role on: RVDT_HARNESS_ADMIN_DSN (the platform's
harness instance; never production, and the guard refuses a fly tunnel). Marked `db`, which CI's
pytest run excludes; selected without the variable, the test fails rather than skips.

The world is the platform after the U19a move: the marts this seed reads, and an empty
retail_velocity_decision_tool schema owned by the app's login. The app's login here is a scratch
role with a generated password, dropped afterwards.
"""
from __future__ import annotations

import os
import secrets
import shlex
import subprocess
import sys
import tomllib
from pathlib import Path

import psycopg2
import pytest
from psycopg2.extensions import make_dsn, parse_dsn

from constants import CATEGORY_MAP

pytestmark = pytest.mark.db

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"   # the image's WORKDIR /app holds app/'s contents (Dockerfile: COPY app/ .)
PROBE_DB = "rvdt_seed_probe"
APP_LOGIN = "rvdt_probe_app"
TABLE = "retail_velocity_decision_tool.stg_category_benchmarks"
WEEKS = ("2025-12-06", "2025-12-13", "2025-12-20", "2025-12-27")
RETAILERS = {1: "Walmart", 2: "Kroger"}


def _release_command() -> list[str]:
    cmd = tomllib.loads((ROOT / "fly.toml").read_text())["deploy"]["release_command"]
    return shlex.split(cmd)


@pytest.fixture
def world():
    admin_dsn = os.environ.get("RVDT_HARNESS_ADMIN_DSN")
    if not admin_dsn:
        pytest.fail("RVDT_HARNESS_ADMIN_DSN is not set: point it at the platform's harness instance", pytrace=False)
    admin = psycopg2.connect(admin_dsn, connect_timeout=5)
    admin.autocommit = True
    password = secrets.token_urlsafe(24)
    with admin.cursor() as c:
        c.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (APP_LOGIN,))
        assert not c.fetchone(), f"{APP_LOGIN} already exists on this instance; refusing to touch it"
        c.execute(f"DROP DATABASE IF EXISTS {PROBE_DB} WITH (FORCE)")
        c.execute(f"CREATE DATABASE {PROBE_DB}")
        c.execute(f"CREATE ROLE {APP_LOGIN} LOGIN NOSUPERUSER PASSWORD %s", (password,))
    probe_admin = make_dsn(admin_dsn, dbname=PROBE_DB)
    lines = sorted(CATEGORY_MAP)
    with psycopg2.connect(probe_admin) as conn, conn.cursor() as c:
        c.execute("CREATE SCHEMA public_marts; "
                  "CREATE TABLE public_marts.dim_stores (store_id int, retailer text); "
                  "CREATE TABLE public_marts.dim_products (sku text, product_line text); "
                  "CREATE TABLE public_marts.fct_scan_data (sku text, store_id int, week_ending date, units_sold int)")
        for sid, retailer in RETAILERS.items():
            c.execute("INSERT INTO public_marts.dim_stores VALUES (%s, %s)", (sid, retailer))
        for i, line in enumerate(lines):
            c.execute("INSERT INTO public_marts.dim_products VALUES (%s, %s)", (f"SKU-{i}", line))
            for sid in RETAILERS:
                for w, week in enumerate(WEEKS):
                    c.execute("INSERT INTO public_marts.fct_scan_data VALUES (%s, %s, %s, %s)",
                              (f"SKU-{i}", sid, week, 10 + i + w + sid))
        c.execute(f"GRANT CONNECT ON DATABASE {PROBE_DB} TO {APP_LOGIN}; "
                  f"GRANT USAGE ON SCHEMA public_marts TO {APP_LOGIN}; "
                  f"GRANT SELECT ON ALL TABLES IN SCHEMA public_marts TO {APP_LOGIN}; "
                  f"CREATE SCHEMA retail_velocity_decision_tool AUTHORIZATION {APP_LOGIN}")
    conn.close()
    p = parse_dsn(admin_dsn)
    app_url = make_dsn(host=p.get("host", "localhost"), port=p.get("port", "5432"), dbname=PROBE_DB,
                       user=APP_LOGIN, password=password)  # libpq form; the seed and its guard take both
    yield probe_admin, app_url
    with admin.cursor() as c:
        c.execute(f"DROP DATABASE IF EXISTS {PROBE_DB} WITH (FORCE)")
        c.execute(f"DROP ROLE IF EXISTS {APP_LOGIN}")
    admin.close()


def _deploy(app_url: str) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in ("ALLOW_PROD_DB", "PGHOST", "PGPORT")}
    env["DATABASE_URL"] = app_url
    cmd = _release_command()
    if cmd[0] == "python":
        cmd[0] = sys.executable
    elif cmd[:3] == ["env", "ALLOW_PROD_DB=1", "python"]:  # what Fly runs; `env` may be absent on Windows
        env["ALLOW_PROD_DB"] = "1"
        cmd = [sys.executable, *cmd[3:]]
    return subprocess.run(cmd, cwd=APP, env=env, capture_output=True, text=True)


def _snapshot(dsn: str):
    with psycopg2.connect(dsn) as conn, conn.cursor() as c:
        c.execute("SELECT pg_get_userbyid(c.relowner) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                  "WHERE n.nspname = 'retail_velocity_decision_tool' AND c.relname = 'stg_category_benchmarks'")
        owner = c.fetchone()
        rows = None
        if owner:
            c.execute(f"SELECT category, retailer, week_ending, avg_velocity, xmin::text FROM {TABLE} ORDER BY 1, 2, 3")
            rows = c.fetchall()
    conn.close()
    return (owner[0] if owner else None), rows


def test_the_release_command_is_the_seed():
    assert _release_command() == ["env", "ALLOW_PROD_DB=1", "python", "seed_benchmarks.py"]


def test_deploy_seeds_an_empty_schema_and_a_second_deploy_changes_nothing(world):
    probe_admin, app_url = world
    assert _snapshot(probe_admin) == (None, None)            # the empty schema the move left

    first = _deploy(app_url)
    assert first.returncode == 0, first.stdout + first.stderr
    owner, rows = _snapshot(probe_admin)
    assert owner == APP_LOGIN
    categories = {CATEGORY_MAP[line] for line in CATEGORY_MAP}
    assert len(rows) == len(categories) * len(RETAILERS) * len(WEEKS)
    assert f"{len(rows)} inserted or updated, 0 deleted" in first.stdout

    second = _deploy(app_url)
    assert second.returncode == 0, second.stdout + second.stderr
    assert "0 inserted or updated, 0 deleted" in second.stdout
    assert _snapshot(probe_admin) == (owner, rows)             # same rows, same xmin: nothing rewritten


def test_a_changed_warehouse_updates_only_what_changed(world):
    probe_admin, app_url = world
    assert _deploy(app_url).returncode == 0
    _, before = _snapshot(probe_admin)
    with psycopg2.connect(probe_admin) as conn, conn.cursor() as c:
        c.execute("DELETE FROM public_marts.fct_scan_data WHERE week_ending = %s", (WEEKS[0],))
        c.execute("UPDATE public_marts.fct_scan_data SET units_sold = units_sold + 7 WHERE week_ending = %s",
                  (WEEKS[1],))
    conn.close()
    r = _deploy(app_url)
    assert r.returncode == 0, r.stdout + r.stderr
    per_week = len(before) // len(WEEKS)
    assert f"{per_week} inserted or updated, {per_week} deleted" in r.stdout
    _, after = _snapshot(probe_admin)
    untouched = [x for x in before if str(x[2]) in WEEKS[2:]]
    assert all(x in after for x in untouched)                 # weeks 3 and 4 keep their xmin


def test_an_empty_warehouse_never_wipes_the_table(world):
    probe_admin, app_url = world
    assert _deploy(app_url).returncode == 0
    snap = _snapshot(probe_admin)
    with psycopg2.connect(probe_admin) as conn, conn.cursor() as c:
        c.execute("TRUNCATE public_marts.fct_scan_data")
    conn.close()
    r = _deploy(app_url)
    assert r.returncode == 0 and "left as it was" in r.stdout
    assert _snapshot(probe_admin) == snap
