"""The chain view: loops found in a saved slice of real transfers."""
from __future__ import annotations

import json
import os
import re
import threading

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.loops import Index, all_loops, loops_through
from app.triage import chain_checks, triage
from app.usdc import SLICE, WINDOW, moves_from

router = APIRouter()
MINUTES_PER_BLOCK = 2 / 60
_cache: dict = {}
_lock = threading.Lock()


def _read(path: str, empty):
    if not os.path.exists(path):
        return empty
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _load() -> dict:
    with _lock:
        if not _cache:
            data = _read(SLICE, None)
            if data is None:
                raise HTTPException(status_code=404, detail="No chain slice has been saved on this host yet.")
            index = Index(moves_from(data["rows"]))
            _cache.update(data=data, index=index, labels=_read("data/labels.json", {}),
                          found=all_loops(index, WINDOW, seconds=20))
        return _cache


def _describe(loop: dict, state: dict) -> dict:
    route, passes, pairs = loop["route"], loop["passes"], state["index"].pairs
    size = len(route)
    two_way = all((route[(i + 1) % size], route[i]) in pairs for i in range(size))
    checks = chain_checks(route, passes)
    return {
        "accounts": [{"address": a, "kind": state["data"]["kinds"].get(a, "not looked up"),
                      "name": state["labels"].get(a, {}).get("name")} for a in route],
        "passes": len(passes),
        "first_pass": [{"from": m.src, "to": m.dst, "usdc": round(m.amount, 2),
                        "block": int(m.clock), "tx": m.tx} for m in passes[0]],
        "checks": checks,
        "points": sum(c["points"] for c in checks if c["state"] == "fired"),
        "points_available": sum(c["points"] for c in checks if c["state"] != "not available"),
        **triage(route, passes, state["data"]["kinds"], state["labels"], two_way, MINUTES_PER_BLOCK),
    }


@router.get("/api/chain")
def chain_view() -> dict:
    state = _load()
    data = state["data"]
    loops = [_describe(x, state) for x in state["found"]["loops"]]
    loops.sort(key=lambda x: (x["verdict"] != "Review first", -x["points"], -x["passes"]))
    return {**{k: v for k, v in data.items() if k not in ("rows", "kinds")},
            "kept": len(data["rows"]), "complete": state["found"]["complete"], "loops": loops}


@router.get("/api/deposit")
def check_deposit(wallet: str) -> dict:
    """The question a venue asks: is this depositor part of a repeating loop?"""
    wallet = wallet.strip().lower()
    if not re.fullmatch(r"0x[0-9a-f]{40}", wallet):
        raise HTTPException(status_code=400, detail="That is not a wallet address.")
    state = _load()
    found = loops_through(state["index"], wallet, WINDOW, seconds=2)
    return {"wallet": wallet, "complete": found["complete"], "searched_to": found["searched_to"],
            "hubs_skipped": len(found["hubs_skipped"]),
            "loops": [_describe(x, state) for x in found["loops"]]}


@router.get("/chain")
def page() -> FileResponse:
    return FileResponse("app/static/chain.html")
