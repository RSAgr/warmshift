"""One AWS Lambda behind a function URL: GET serves the page, POST returns a plan."""
import base64
import json
from pathlib import Path

from solver import plan

PAGE = Path(__file__).with_name("index.html")


def _reply(status, body, kind="application/json"):
    return {"statusCode": status, "headers": {"content-type": kind}, "body": body}


def _check(data):
    guards, posts, temps = data["guards"], data["posts"], data["temps"]
    if not (1 <= len(guards) <= 30 and 1 <= len(posts) <= 20 and 1 <= len(temps) <= 48):
        raise ValueError("Use 1 to 30 guards, 1 to 20 posts and up to 24 hours.")
    if len(set(guards)) != len(guards) or not all(isinstance(g, str) and g.strip() for g in guards):
        raise ValueError("Every guard needs a different name.")
    for p in posts:
        if not str(p["name"]).strip() or p["exposure"] not in (1, 2, 3):
            raise ValueError("Every post needs a name and an exposure of 1, 2 or 3.")
    temps = [float(t) for t in temps]
    rules = {k: float(v) for k, v in data.get("rules", {}).items()
             if k in ("cold_below", "cold_limit", "mild_limit", "allow_gap")}
    if any(rules.get(k, 1) < 1 for k in ("cold_limit", "mild_limit")):
        raise ValueError("Time outside must be at least 30 minutes.")
    absent = {g: max(int(t), 0) for g, t in data.get("absent", {}).items() if g in guards}
    load = {g: int(v) for g, v in data.get("start_load", {}).items() if g in guards}
    return guards, posts, temps, rules, absent, load


def handler(event, context=None):
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    if method == "GET":
        return _reply(200, PAGE.read_text(encoding="utf-8"), "text/html; charset=utf-8")
    try:
        body = event.get("body") or ""
        if event.get("isBase64Encoded"):
            body = base64.b64decode(body).decode()
        args = _check(json.loads(body))
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        return _reply(400, json.dumps({"error": str(error)}))
    return _reply(200, json.dumps(plan(*args)))
