"""Read-only views of the same reconciled workouts shown in History."""

from math import isfinite


def references(entries):
    keys = ("id", "date", "title", "kind", "time", "minutes", "device")
    return [{k: e[k] for k in keys if k in e} for e in entries if not e.get("review")]


def query(entries, request):
    """Return individual measurements and matches without exposing notes or recovery data."""
    ids = request["ids"]
    if not isinstance(ids, list) or not all(isinstance(x, str) for x in ids):
        raise ValueError()
    requested = set(ids)
    bounds = {k: request[k] for k in ("gt", "gte", "lt", "lte") if k in request}
    for n in bounds.values():
        if type(n) not in (float, int) or not isfinite(n):
            raise ValueError()
    details, matches = {}, []
    for e in entries:
        if e["id"] not in requested or e.get("review"):
            continue
        km = e.get("km")
        sets = e.get("sets") or []
        details[e["id"]] = dict(
            km=km, hr=e.get("hr"), sets=len(sets),
            exercises=len({s.get("exercise") or s.get("name") for s in sets}),
        )
        if not bounds or (km is not None and all(
            {"gt": km > n, "gte": km >= n, "lt": km < n, "lte": km <= n}[op]
            for op, n in bounds.items()
        )):
            matches.append(e["id"])
    return dict(details=details, matches=matches,
                total_km=sum(details[key]["km"] or 0 for key in matches))


def running(entries, today):
    """Include empty months between the first run and today. Future months have no value."""
    runs = [e for e in entries if e["kind"] == "run" and not e.get("review") and e["date"] <= today]
    first = min((int(e["date"][:4]) for e in runs), default=int(today[:4]))
    years = {}
    for year in range(first, int(today[:4]) + 1):
        months = [0 if f"{year}-{m:02}" <= today[:7] else None for m in range(1, 13)]
        years[str(year)] = dict(months=months, runs=0, km=0, longest=0, comparable=0)
    for e in runs:
        y = years[e["date"][:4]]
        km = e.get("km") or 0
        y["months"][int(e["date"][5:7]) - 1] += km
        y["km"] += km
        if e["date"][5:] <= today[5:]:
            y["comparable"] += km
        y["runs"] += 1
        y["longest"] = max(y["longest"], km)
    return years
