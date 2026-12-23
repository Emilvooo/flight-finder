import asyncio
import random

import pytest

import main
from flight_finder import build_combos

ORIGINS = ["AMS", "EIN", "GRQ"]
DESTS = ["BCN", "GRO"]
SHIFTS = [(f"2027-01-{dep}", f"2027-01-{ret}") for dep in (10, 11, 12) for ret in (12, 13, 14)]


def _search(monkeypatch, return_from, return_to):
    rng = random.Random(7)
    legs = {}

    async def route(frm, to, dep, ret, *query):
        await asyncio.sleep(rng.random() / 1000)
        price = None if rng.random() < 0.2 else float(rng.randint(20, 400))
        legs[(frm, to, dep)] = price
        return {"flights": [{"price": price, "name": f"{frm}{to}", "depart_date": dep}]}

    async def run():
        task = {"events": asyncio.Queue(), "hits": 0, "dest_airports": {}, "origin_airports": {}}
        await main._search_combi(task, ORIGINS, DESTS, SHIFTS, (1, "economy", 0), return_from, return_to)
        events = [task["events"].get_nowait() for _ in range(task["events"].qsize())]
        return task, events

    monkeypatch.setattr(main, "_route", route)
    task, events = asyncio.run(run())
    best = {key: {"price": price} for key, price in legs.items() if price is not None}
    return task, events, build_combos(best, best, ORIGINS, DESTS, SHIFTS, return_from, return_to)


@pytest.mark.parametrize("return_from, return_to", [
    (None, None),
    (["GRO", "PMI"], None),
    (["BCN"], ["AMS", "RTM"]),
])
def test_live_combi_results_match_a_full_rebuild(monkeypatch, return_from, return_to):
    task, events, expected = _search(monkeypatch, return_from, return_to)

    assert task["total_found"] == len(expected)
    assert task["results"][0]["total_price"] == expected[0]["total_price"]

    cells, dates, top = {}, {}, []
    for event in events[:-1]:
        cells.update(event["data"].get("cell_best", {}))
        dates.update(event["data"].get("date_best", {}))
        top = event["data"].get("new_combos", top)
    assert [c["total_price"] for c in top] == [c["total_price"] for c in expected[:15]]
    assert dates == events[-1]["data"]["date_best"]

    cheapest = {}
    for combo in expected:
        cheapest.setdefault(f"{combo['origin']}>{combo['dest_out']}", combo["total_price"])
    assert cells == cheapest


def test_every_date_with_a_price_has_a_result(monkeypatch):
    task, events, _ = _search(monkeypatch, None, None)
    shown = {main._combo_dates(c) for c in task["results"]}
    assert shown == set(events[-1]["data"]["date_best"])
