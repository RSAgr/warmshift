"""One AWS Lambda behind a function URL. GET serves the page and POST returns a plan."""
import base64
import json
import math
from pathlib import Path

from solver import DEFAULT_RULES, plan

PAGE = Path(__file__).with_name("index.html")


def _reply(status, body, kind="application/json"):
    return {"statusCode": status, "headers": {"content-type": kind, "cache-control": "no-store"},
            "body": body}


def _number(x, low, high):
    if type(x) not in (int, float) or not math.isfinite(x) or not low <= x <= high:
        raise ValueError("Invalid numeric value")
    return x


def _integer(x, low, high):
    if type(x) is not int:
        raise ValueError("Expected a whole number")
    return _number(x, low, high)


def _names(names):
    if (not all(isinstance(g, str) and g.strip() == g and 0 < len(g) <= 64 for g in names)
            or len(set(g.casefold() for g in names)) != len(names)):
        raise ValueError("Use distinct names of up to 64 characters")


def _check(data):
    guards, posts, temps = data["guards"], data["posts"], data["temps"]
    if (not all(isinstance(v, list) for v in (guards, posts, temps))
            or not (1 <= len(guards) <= 30 and 1 <= len(posts) <= 20 and 1 <= len(temps) <= 48)):
        raise ValueError("Use 1 to 30 guards, 1 to 20 posts and up to 24 hours.")
    _names(guards)
    _names([p["name"] for p in posts])
    for p in posts:
        _integer(p["exposure"], 1, 3)
        if type(p.get("mandatory", True)) is not bool:
            raise ValueError("Invalid post priority")
    temps = [_number(t, -100, 70) for t in temps]
    rules = {k: data.get("rules", {}).get(k, v) for k, v in DEFAULT_RULES.items()}
    _number(rules["cold_below"], -100, 70)
    for key in ("cold_limit", "mild_limit", "rotation", "allow_gap", "wet_cold"):
        _integer(rules[key], int(key.endswith("_limit")), 1 if key in ("wet_cold", "allow_gap") else 48)
    if rules["cold_limit"] > rules["mild_limit"]:
        raise ValueError("Cold limit exceeds normal limit")
    n = len(temps)
    absent = {g: _integer(t, 0, n-1) for g, t in data.get("absent", {}).items() if g in guards}
    load = {g: _integer(v, 0, 10**9) for g, v in data.get("start_load", {}).items() if g in guards}
    weather = data.get("weather")
    if weather is not None:
        if not isinstance(weather, list) or len(weather) != n:
            raise ValueError("Incomplete weather")
        for w in weather:
            _number(w["feels"], -150, 100)
            _number(w["wind"], 0, 500)
            _number(w["rain"], 0, 1000)
    prev = data.get("previous")
    locked = _integer(data.get("locked", 0), 0, n-1)
    if prev is not None:
        if not isinstance(prev, list) or len(prev) != n:
            raise ValueError("Incomplete schedule")
        for i, s in enumerate(prev):
            duty = s["duty"]
            if set(duty.keys()) != set(guards):
                raise ValueError("Roster changed")
            held = set()
            for g, p in duty.items():
                if i < locked and (p == "absent") != (absent.get(g, n) <= i):
                    raise ValueError("Cannot change a completed absence")
                if p is not None and p != "absent":
                    _integer(p, 0, len(posts)-1)
                    if p in held:
                        raise ValueError("Duplicate assignment")
                    held.add(p)
        prev = [{"duty": s["duty"]} for s in prev]
    elif locked:
        raise ValueError("Missing accepted schedule")
    return guards, posts, temps, rules, absent, load, weather, prev, locked


def handler(event, context=None):
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    if method == "GET":
        return _reply(200, PAGE.read_text(encoding="utf-8"), "text/html; charset=utf-8")
    if method != "POST":
        return _reply(405, '{"error":"POST required"}')
    try:
        body = event.get("body") or ""
        if len(body) > 300000:
            raise ValueError("Schedule too large")
        if event.get("isBase64Encoded"):
            body = base64.b64decode(body).decode()
        args = _check(json.loads(body))
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError, RecursionError) as error:
        return _reply(400, json.dumps({"error": str(error)}))
    return _reply(200, json.dumps(plan(*args)))
