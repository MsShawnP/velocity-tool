"""Sentry must not ship stack-frame locals: a failed connect holds the full
DATABASE_URL (password included) in a local called `dsn`."""
from __future__ import annotations

import ast
from pathlib import Path

RUN = Path(__file__).resolve().parent.parent / "app" / "run.py"


def _sentry_init_kwargs() -> dict:
    for node in ast.walk(ast.parse(RUN.read_text(encoding="utf-8"))):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "init"
            and getattr(node.func.value, "id", None) == "sentry_sdk"
        ):
            return {k.arg: k.value for k in node.keywords}
    raise AssertionError("sentry_sdk.init not found in app/run.py")


def test_sentry_drops_local_variables_and_pii():
    kw = _sentry_init_kwargs()
    for name in ("include_local_variables", "send_default_pii"):
        assert name in kw, f"sentry_sdk.init must set {name}=False"
        assert isinstance(kw[name], ast.Constant) and kw[name].value is False
