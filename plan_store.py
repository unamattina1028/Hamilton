"""Atomic JSON persistence for saved plans.

Kept independent of Streamlit so it can be tested from the command line.
"""

from __future__ import annotations

import json
import os
from copy import deepcopy
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SAVED_FILE = ROOT / "data" / "saved_plans.json"


def _read_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def load_saved_store() -> dict:
    if not SAVED_FILE.exists():
        return {"schema_version": "1.0", "updated_at": None, "plans": []}
    data = _read_json(SAVED_FILE)
    if not isinstance(data, dict) or not isinstance(data.get("plans"), list):
        raise ValueError("saved_plans.json 结构不正确")
    return data


def save_saved_store(store: dict) -> None:
    store["updated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    tmp = SAVED_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, SAVED_FILE)


def upsert_plan(plan: dict) -> None:
    store = load_saved_store()
    plans = [p for p in store["plans"] if p.get("plan_id") != plan.get("plan_id")]
    plans.insert(0, deepcopy(plan))
    store["plans"] = plans[:30]
    save_saved_store(store)


def delete_saved_plan(plan_id: str) -> None:
    store = load_saved_store()
    store["plans"] = [p for p in store["plans"] if p.get("plan_id") != plan_id]
    save_saved_store(store)
