"""WarmShift rota solver. Pure Python, deterministic, no dependencies.

A night is a list of slots (30 minutes each). In every slot each post needs one
guard. Guards without a post are resting indoors. No guard should stay outside
longer than the limit for that slot's temperature.
"""

from itertools import combinations, islice

DEFAULT_RULES = {"cold_below": 10.0, "cold_limit": 5, "mild_limit": 8, "allow_gap": 0}
REST = None
BEAM = 60                                   # partial repairs kept per half hour


def limit_for(temp, rules):
    return rules["cold_limit"] if temp < rules["cold_below"] else rules["mild_limit"]


def _weight(temp, rules):
    return 2 if temp < rules["cold_below"] else 1


def plan(guards, posts, temps, rules=None, absent=None, start_load=None):
    """guards: [name]; posts: [{name, exposure 1-3}]; temps: [C per slot];
    absent: {name: first slot missed}; start_load: {name: earlier cold load}."""
    rules = {**DEFAULT_RULES, **(rules or {})}
    absent = absent or {}
    history = {g: (start_load or {}).get(g, 0) for g in guards}

    # Guards are interchangeable, so build tonight's rows first, then hand the
    # lightest row to whoever has done the most cold duty before tonight.
    rows = _run(guards, posts, temps, rules, {})["load"]
    lightest = sorted(range(len(guards)), key=lambda i: (rows[guards[i]], i))
    heaviest = sorted(guards, key=lambda g: -history[g])
    seats = list(guards)
    if any(history.values()):
        for i, g in zip(lightest, heaviest):
            seats[i] = g

    result = _run(seats, posts, temps, rules, {})
    if absent:
        previous = result["slots"]
        fresh = _run(seats, posts, temps, rules, absent)["slots"]
        fixed = _repair(seats, posts, temps, rules, absent, previous)
        # Keep whichever misses fewer rests, then whichever changes less.
        slots = min((fixed, fresh), key=lambda x: (_late(x), _changes(previous, x, seats)))
        result = {"slots": slots, "problems": _summarise(slots, seats, posts, absent),
                  "load": _load(slots, seats, posts, rules),
                  "changed": _changes(previous, slots, seats), "before": previous,
                  "changed_if_rebuilt": _changes(previous, fresh, seats)}
    result["load"] = {g: history[g] + result["load"][g] for g in guards}
    return result


def _run(guards, posts, temps, rules, absent):
    previous = _run(guards, posts, temps, rules, {})["slots"] if absent else None

    since = {g: 0 for g in guards}          # slots outdoors without a rest
    load = {g: 0 for g in guards}
    where = {}                              # guard -> post index
    slots, problems = [], []

    for t, temp in enumerate(temps):
        here = [g for g in guards if absent.get(g, len(temps)) > t]
        limit = limit_for(temp, rules)
        # Posts are listed most important first. If allowed, a short team leaves
        # the last ones empty so that someone can still be indoors.
        active = len(posts)
        if rules["allow_gap"] and 1 < len(here) <= len(posts):
            active = len(here) - 1
        where = {g: p for g, p in where.items() if g in here and p < active}
        spare = max(len(here) - active, 0)
        old = previous[t] if previous else None

        def old_rest(g):
            return old is not None and old["duty"].get(g, 0) is REST

        # Who has to come in now so that nobody later runs over the limit.
        # A guard's deadline counts the colder, stricter slots still to come.
        if spare and where:
            ahead = [limit_for(x, rules) for x in temps[t:]]

            def deadline(g):
                return next((j for j, cap in enumerate(ahead) if since[g] + 1 + j > cap),
                            len(temps))

            queue = sorted(where, key=lambda g: (deadline(g), -since[g],
                                                  -posts[where[g]]["exposure"],
                                                  not old_rest(g), -load[g], guards.index(g)))
            need = max((i % spare + 1 for i, g in enumerate(queue)
                        if deadline(g) <= i // spare), default=0)
            resting = [g for g in here if g not in where]
            need = min(need, len(resting))
            for g in queue[:need]:
                del where[g]
            just_in = set(queue[:need])
        else:
            just_in = set()

        # Fill empty posts in order of importance, from the most rested and least loaded.
        empty = [p for p in range(active) if p not in where.values()]
        free = sorted((g for g in here if g not in where and g not in just_in),
                      key=lambda g: (since[g] != 0, load[g], guards.index(g)))
        for p in empty:
            if not free:
                break
            where[free.pop(0)] = p

        duty = {}
        for g in guards:
            if g not in here:
                duty[g] = "absent"
            elif g in where:
                duty[g] = where[g]
                since[g] += 1
                load[g] += posts[where[g]]["exposure"] * _weight(temp, rules)
            else:
                duty[g] = REST
                since[g] = 0

        unmanned = [p for p in range(len(posts)) if p not in where.values()]
        over = [g for g in where if since[g] > limit]
        slots.append({"temp": temp, "limit": limit, "duty": duty,
                      "unmanned": unmanned, "over": over})

    problems = _summarise(slots, guards, posts, absent)
    changed = 0
    if previous:
        changed = sum(1 for a, b in zip(previous, slots) for g in guards
                      if b["duty"][g] != "absent" and a["duty"][g] != b["duty"][g])
    return {"slots": slots, "problems": problems, "load": load, "changed": changed}


def _repair(guards, posts, temps, rules, absent, previous):
    """Search for a rota that stays close to the one already handed out.

    Half hours before the first absence are copied. After that, each step tries
    different resting guards and keeps the best partial rotas (a beam search),
    ranked by missed rests first and changed duties second.
    """
    start = min(min(absent.values()), len(temps))
    since = {g: 0 for g in guards}
    for slot in previous[:start]:
        for g in guards:
            since[g] = since[g] + 1 if isinstance(slot["duty"][g], int) else 0
    where = {}
    if start:
        where = {g: p for g, p in previous[start - 1]["duty"].items() if isinstance(p, int)}
    beam = [((0, 0, 0), since, where, list(previous[:start]))]

    for t in range(start, len(temps)):
        here = [g for g in guards if absent.get(g, len(temps)) > t]
        active = len(posts)
        if rules["allow_gap"] and 1 < len(here) <= len(posts):
            active = len(here) - 1
        spare = max(len(here) - active, 0)
        limit = limit_for(temps[t], rules)
        ahead = [limit_for(x, rules) for x in temps[t + 1:]]
        old = previous[t]["duty"]
        seen = {}
        for (late, changes, _), since, where, slots in beam:
            pool = sorted(here, key=lambda g: (old[g] is not REST, -since[g], guards.index(g)))
            for resting in islice(combinations(pool, spare), 20):
                working = [g for g in pool if g not in resting]
                for plans in ((old, where), (where, old)):
                    seats = _assign(working, active, plans)
                    now = {g: since[g] + 1 if g in seats else 0 for g in guards}
                    duty = {g: "absent" if g not in here else seats.get(g, REST) for g in guards}
                    missed = late + sum(1 for g in seats if now[g] > limit)
                    moved = changes + sum(1 for g in here if duty[g] != old[g])
                    score = (missed + _doomed(now, seats, spare, ahead), moved, missed)
                    key = (tuple(now.values()), tuple(duty.values()))
                    if key not in seen or score < seen[key][0]:
                        record = {"temp": temps[t], "limit": limit, "duty": duty,
                                  "unmanned": [p for p in range(len(posts)) if p not in seats.values()],
                                  "over": [g for g in seats if now[g] > limit]}
                        seen[key] = (score, now, seats, slots + [record])
        ranked = sorted(seen.values(), key=lambda x: x[0])[:BEAM]
        beam = [((x[0][2], x[0][1], x[0][0]), x[1], x[2], x[3]) for x in ranked]
    return min(beam, key=lambda x: x[0][:2])[3]


def _assign(working, active, plans):
    """Give each working guard a post, preferring the plans in the order given."""
    seats, taken = {}, set()
    for source in plans:
        for g in working:
            p = source.get(g)
            if g not in seats and isinstance(p, int) and p < active and p not in taken:
                seats[g] = p
                taken.add(p)
    empty = (p for p in range(active) if p not in taken)
    for g in working:
        if g not in seats:
            p = next(empty, None)
            if p is None:
                break
            seats[g] = p
    return seats


def _doomed(since, seats, spare, ahead):
    """Guards who can no longer all be relieved in time, seen from this half hour."""
    if not spare:
        return 0
    deadlines = sorted(next((j for j, cap in enumerate(ahead) if since[g] + 1 + j > cap), len(ahead))
                       for g in seats)
    return sum(1 for i, d in enumerate(deadlines) if d < i // spare)


def _late(slots):
    return sum(len(s["over"]) for s in slots)


def _changes(before, after, guards):
    return sum(1 for a, b in zip(before, after) for g in guards
               if b["duty"][g] != "absent" and a["duty"][g] != b["duty"][g])


def _load(slots, guards, posts, rules):
    return {g: sum(posts[s["duty"][g]]["exposure"] * _weight(s["temp"], rules)
                   for s in slots if isinstance(s["duty"][g], int)) for g in guards}


def guards_needed(posts, limit):
    """Smallest team that covers every post and keeps everyone within the limit."""
    n = len(posts)
    spare = 1
    while -(-n // spare) > limit:
        spare += 1
    return n + spare


def _summarise(slots, guards, posts, absent):
    out = []
    empty = [i for i, s in enumerate(slots) if s["unmanned"]]
    if empty:
        names = sorted({posts[p]["name"] for i in empty for p in slots[i]["unmanned"]})
        out.append({"kind": "unmanned", "from": empty[0], "to": empty[-1], "posts": names})
    over = [i for i, s in enumerate(slots) if s["over"]]
    if over:
        tight = min(s["limit"] for s in slots)
        present = len([g for g in guards if absent.get(g, len(slots)) > over[-1]])
        out.append({"kind": "no_rest", "from": over[0], "to": over[-1],
                    "guards": [g for g in guards if any(g in slots[i]["over"] for i in over)],
                    "extra": max(guards_needed(posts, tight) - present, 1)})
    return out
