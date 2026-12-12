"""Live train status: fetch (requests) + normalise. Works in demo mode without an API key.

To use a real API set these environment variables:
  RAIL_API_URL   e.g. https://<provider-host>/live-status?trainNo={train_no}
  RAIL_API_KEY   your key
  RAIL_API_HOST  (optional) value for the X-RapidAPI-Host header if the provider is on RapidAPI
Then adapt `normalise()` to the JSON shape your provider returns.
(There is no free official Indian Railways API; most people use a third-party provider.)
"""
import os
import random
from datetime import datetime, timedelta

import requests

DEMO_STATIONS = ["New Delhi", "Kanpur Central", "Prayagraj", "Pt DD Upadhyaya Jn",
                 "Patna Jn", "Asansol Jn", "Howrah Jn"]


def _demo(train_no):
    rng = random.Random(train_no)
    t = datetime.now().replace(second=0, microsecond=0) - timedelta(hours=8)
    delay, rows = 0, []
    current = rng.randint(2, len(DEMO_STATIONS) - 2)
    for i, name in enumerate(DEMO_STATIONS):
        t += timedelta(hours=rng.randint(2, 3), minutes=rng.randint(0, 40))
        delay = max(0, delay + rng.randint(-5, 25))
        done = i <= current
        rows.append({
            "station": name,
            "sched_arr": t.strftime("%H:%M"),
            "sched_dep": (t + timedelta(minutes=5)).strftime("%H:%M"),
            "act_arr": (t + timedelta(minutes=delay)).strftime("%H:%M") if done else "--",
            "act_dep": (t + timedelta(minutes=delay + 5)).strftime("%H:%M") if done else "--",
            "delay_min": delay,
            "passed": done,
        })
    return {"train_no": train_no, "train_name": f"Demo Express {train_no}",
            "current_station": DEMO_STATIONS[current], "stations": rows, "demo": True}


def normalise(raw, train_no):
    """Convert the provider's JSON into our structure. EDIT THIS for your API."""
    stations = [{
        "station": s.get("station_name", "?"),
        "sched_arr": s.get("sta", "--"), "sched_dep": s.get("std", "--"),
        "act_arr": s.get("eta", "--"), "act_dep": s.get("etd", "--"),
        "delay_min": int(s.get("delay", 0) or 0),
        "passed": bool(s.get("has_passed", False)),
    } for s in raw.get("data", {}).get("stations", [])]
    current = next((s["station"] for s in reversed(stations) if s["passed"]), "Not started")
    return {"train_no": train_no, "train_name": raw.get("data", {}).get("train_name", train_no),
            "current_station": current, "stations": stations, "demo": False}


def get_live_status(train_no):
    url, key = os.environ.get("RAIL_API_URL"), os.environ.get("RAIL_API_KEY")
    if not (url and key):
        return _demo(train_no)
    headers = {"X-RapidAPI-Key": key}
    if os.environ.get("RAIL_API_HOST"):
        headers["X-RapidAPI-Host"] = os.environ["RAIL_API_HOST"]
    resp = requests.get(url.format(train_no=train_no), headers=headers, timeout=10)
    resp.raise_for_status()
    return normalise(resp.json(), train_no)
