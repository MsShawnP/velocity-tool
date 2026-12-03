"""Public display labels for Cinderhaven's trade partners.

Queries and thresholds run on the real names. Anything rendered (dropdowns,
headlines, grids, charts, Excel and PDF files, file names) goes through here,
so a real retailer name never sits beside a Cinderhaven dollar figure.
Source: reference/retailer_display_labels.json, copied from Void Finder main.

Names not in the map pass through unchanged.
"""

from __future__ import annotations

import json
from pathlib import Path

_PATH = Path(__file__).resolve().parent.parent / "reference" / "retailer_display_labels.json"


def _load() -> tuple[dict, list]:
    # Fail loudly: a missing map would put real names on a public page.
    raw = json.loads(_PATH.read_text(encoding="utf-8"))
    names, ids = {}, []
    for group in ("retailers", "distributors"):
        for partner_id, entry in raw[group].items():
            names[entry["name"]] = entry["label"]
            ids.append(partner_id)
    names["Regional"] = names["Regional Group"]  # this tool's short name for it
    return names, ids


_NAMES, _IDS = _load()


def label(name):
    """Label to start a line, cell or menu entry: 'National mass retailer'."""
    text = _NAMES.get(name, name)
    return text[:1].upper() + text[1:] if isinstance(text, str) else text


def in_sentence(name):
    """Label inside a sentence: 'the national mass retailer'."""
    text = _NAMES.get(name, name)
    if text != name and text.endswith(("retailer", "grocer")):
        return f"the {text}"
    return text


def options(names: list[str]) -> list[dict]:
    """Dropdown options: the label is shown, the real name stays the value."""
    return [{"label": label(n), "value": n} for n in names]


def slug(name: str) -> str:
    """Label for a file name: 'national_mass_retailer'."""
    return label(name).lower().replace(" ", "_")


def store_label(store_id):
    """'RET-KROGER-S0021' shows as 'S0021'."""
    for partner_id in _IDS:
        if isinstance(store_id, str) and store_id.startswith(partner_id + "-"):
            return store_id[len(partner_id) + 1:]
    return store_id
