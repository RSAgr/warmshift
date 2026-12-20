"""Deterministic half-hour scheduling. A post swap is never a warm break."""
from itertools import combinations, islice
from math import ceil

DEFAULT_RULES = dict(cold_below=10, cold_limit=5, mild_limit=8, allow_gap=0,
                     rotation=4, wet_cold=1)
REST = None
BEAM = 40


def limit_for(temp, rules):
    return rules["cold_limit"] if temp < rules["cold_below"] else rules["mild_limit"]


def guards_needed(posts, limit):
    return len(posts) + ceil(len(posts) / limit)


def _weather(temps, weather, rules):
    for i, temp in enumerate(temps):
        w = weather[i] if weather else {}
        feels = w.get("feels", temp)
        rain = w.get("rain", 0)
        cold = min(feels, temp) < rules["cold_below"] or bool(rules["wet_cold"] and rain > 0)
        yield dict(temp=temp, feels=feels, rain=rain, wind=w.get("wind", 0), cold=cold,
                   limit=rules["cold_limit"] if cold else rules["mild_limit"])


def _priority(posts):
    # Old API callers used list order and implicitly allowed only the final post.
    legacy = not any("mandatory" in p for p in posts)
    required = [i for i, p in enumerate(posts)
                if p.get("mandatory", not legacy or i < len(posts)-1)]
    return required, required + [i for i in range(len(posts)) if i not in required]


def _record(weather, duty, since, count):
    held = {p for p in duty.values() if type(p) is int}
    now = {g: since[g]+1 if type(p) is int else 0 for g, p in duty.items()}
    return now, dict(weather, duty=duty, unmanned=[p for p in range(count) if p not in held],
                     over=[g for g in duty if now[g] > weather["limit"]])


def _assign(working, active, *preferences):
    seats = {}
    free = dict.fromkeys(active)
    for source in preferences:
        for g in working:
            p = source.get(g)
            if g not in seats and p in free:
                seats[g] = p
                del free[p]
    seats.update(zip((g for g in working if g not in seats), free))
    return seats


def _rotate(where, posts):
    # Weave more and less exposed posts into a single cycle.
    ranked = sorted(where.values(), key=lambda p: (-posts[p]["exposure"], p))
    ring = []
    while ranked:
        ring.append(ranked.pop(0))
        if ranked:
            ring.append(ranked.pop())
    successor = dict(zip(ring, ring[1:] + ring[:1]))
    return {g: successor[p] for g, p in where.items()}


def _load(slots, guards, posts):
    return {g: sum(posts[s["duty"][g]]["exposure"] * (2 if s["cold"] else 1)
                   for s in slots if type(s["duty"][g]) is int) for g in guards}


def _build(guards, posts, conditions, rules, absent, prefix):
    """A regular rotation, also used as the fallback candidate on repairs."""
    _, order = _priority(posts)
    slots = []
    since = dict.fromkeys(guards, 0)
    load = dict.fromkeys(guards, 0)
    where = {}
    for t, w in enumerate(conditions):
        here = [g for g in guards if absent.get(g, len(conditions)) > t]
        if t < len(prefix):
            duty = prefix[t]["duty"].copy()
            where = {g: d for g, d in duty.items() if type(d) is int}
        else:
            active = order[:len(here)]
            spare = len(here) - len(active)
            if spare:
                # Start staggering relief immediately, including on milder nights.
                # The longest waiting guards leave first. A sheltered duty still counts.
                queue = sorted(where, key=lambda g: (-since[g], -posts[where[g]]["exposure"],
                                                       -load[g], guards.index(g)))
                relief = set([g for g in queue if g in here][:spare])
                available = [g for g in here if g not in relief]
                available.sort(key=lambda g: (g not in where, load[g]))
                if not t:
                    available = here[:len(active)]
                where = _assign(available[:len(active)], active, where)
            else:
                where = _assign(here, active, where)
                if t and rules["rotation"] and t % rules["rotation"] == 0:
                    where = _rotate(where, posts)
            duty = {g: where.get(g) if g in here else "absent" for g in guards}
        since, slot = _record(w, duty, since, len(posts))
        for g, p in where.items():
            load[g] += posts[p]["exposure"] * (2 if w["cold"] else 1)
        slots.append(slot)
    return slots


def _repair(guards, posts, conditions, rules, absent, previous, start):
    """Search suffixes only. Penalize late rests, then gaps, then changed assignments."""
    required, order = _priority(posts)
    since = dict.fromkeys(guards, 0)
    where, frozen = {}, []
    for t in range(start):
        duty = previous[t]["duty"].copy()
        since, slot = _record(conditions[t], duty, since, len(posts))
        where = {g: p for g, p in duty.items() if type(p) is int}
        frozen.append(slot)
    beam = [((0, 0, 0), since, where, frozen)]
    for t in range(start, len(conditions)):
        w = conditions[t]
        here = [g for g in guards if absent.get(g, len(conditions)) > t]
        old = previous[t]["duty"]
        full = min(len(here), len(posts))
        minimum = min(full, max(1, len(required))) if rules["allow_gap"] else full
        # No more optional vacancies than are useful for simultaneous relief.
        minimum = max(minimum, full - ceil(full / min(c["limit"] for c in conditions[t:])))
        seen = {}
        for (late, gaps, moved), since, where, slots in beam:
            queue = sorted(here, key=lambda g: (-since[g], old[g] is not REST))
            for count in range(full, minimum-1, -1):
                spare = len(here)-count
                candidates = islice(combinations(queue, spare), 10)
                for rest in candidates:
                    working = [g for g in here if g not in rest]
                    if not spare:
                        seats = _assign(working, order[:count], where)
                        if t and rules["rotation"] and t % rules["rotation"] == 0:
                            seats = _rotate(seats, posts)
                    else:
                        seats = _assign(working, order[:count], old, where)
                    duty = {g: seats.get(g) if g in here else "absent" for g in guards}
                    now, slot = _record(w, duty, since, len(posts))
                    score = (late + len(slot["over"]), gaps + full-count,
                             moved + sum(duty[g] != old[g] for g in here))
                    key = tuple(now.values()), tuple(duty.values())
                    if key not in seen or score < seen[key][0]:
                        seen[key] = (score, now, seats, slots+[slot])
        # Keep different rest patterns alive when several guards approach a deadline.
        def rank(item):
            (late, gaps, moved), now, _, _ = item
            due = sorted((now[g] for g in here), reverse=True)
            capacity = len(here)-minimum
            risk = 0
            if capacity:
                for i, elapsed in enumerate(due):
                    if any(elapsed+j > c["limit"] for j, c in enumerate(
                            conditions[t+1:t+1+i//capacity], 1)):
                        risk += 1
            return late+risk, late, gaps, moved
        beam = sorted(seen.values(), key=rank)[:BEAM]
    return min(beam, key=lambda item: item[0])[3]


def _changes(before, after, guards):
    return sum(1 for a, b in zip(before, after) for g in guards
               if b["duty"][g] != "absent" and a["duty"][g] != b["duty"][g])


def _summary(slots, guards, posts, absent):
    out = []
    required, _ = _priority(posts)
    empty = [i for i, s in enumerate(slots) if s["unmanned"]]
    if empty:
        ids = sorted({p for i in empty for p in slots[i]["unmanned"]})
        out.append(dict(kind="unmanned", **{"from": empty[0]}, to=empty[-1],
                        posts=[posts[p]["name"] for p in ids],
                        mandatory=[posts[p]["name"] for p in ids if p in required]))
    over = [i for i, s in enumerate(slots) if s["over"]]
    if over:
        present = sum(absent.get(g, len(slots)) > over[-1] for g in guards)
        needed = guards_needed(posts, min(s["limit"] for s in slots))
        out.append(dict(kind="no_rest", **{"from": over[0]}, to=over[-1],
                        guards=[g for g in guards if any(g in slots[i]["over"] for i in over)],
                        extra=max(needed-present, 1)))
    return out


def plan(guards, posts, temps, rules=None, absent=None, start_load=None,
         weather=None, previous=None, locked=None):
    """previous is the last accepted schedule. locked counts immutable half-hours."""
    rules = {**DEFAULT_RULES, **(rules or {})}
    absent = absent or {}
    history = {g: (start_load or {}).get(g, 0) for g in guards}
    conditions = list(_weather(temps, weather, rules))
    seats = list(guards)
    if previous is None:
        previous = _build(seats, posts, conditions, rules, {}, [])
        if any(history.values()):
            load = _load(previous, guards, posts)
            lightest = sorted(range(len(guards)), key=lambda i: load[guards[i]])
            for i, g in zip(lightest, sorted(guards, key=lambda g: -history[g])):
                seats[i] = g
            previous = _build(seats, posts, conditions, rules, {}, [])
        if rules["allow_gap"] and any(s["over"] for s in previous):
            previous = _repair(seats, posts, conditions, rules, {}, previous, 0)
        # Replay sequential departures for clients without a stored snapshot.
        # Only one event is visible at a time, so later reports cannot rewrite it.
        events = sorted({t for t in absent.values() if t < len(temps)})
        if len(events) > 1:
            for event in events:
                known = {g: t for g, t in absent.items() if t <= event}
                revised = plan(guards, posts, temps, rules, known, history,
                               weather, previous, event)
                previous = revised["slots"]
            return revised
        start = min(events, default=len(temps))
    else:
        start = locked if locked is not None else min(absent.values(), default=0)
    slots = previous
    result = {"changed": 0}
    if start < len(temps):
        fresh = _build(seats, posts, conditions, rules, absent, previous[:start])
        fixed = _repair(seats, posts, conditions, rules, absent, previous, start)
        def score(candidate):
            return (sum(len(s["over"]) for s in candidate),
                    sum(len(s["unmanned"]) for s in candidate), _changes(previous, candidate, guards))
        slots = min([fixed, fresh], key=score)
        result.update(before=previous, changed=_changes(previous, slots, guards),
                      changed_if_rebuilt=_changes(previous, fresh, guards))
    load = _load(slots, guards, posts)
    result.update(slots=slots, problems=_summary(slots, guards, posts, absent),
                  load={g: history[g] + load[g] for g in guards})
    return result
