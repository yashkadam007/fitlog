"""Minimise exports before storage. No GPS, raw heart samples, or free-form notes."""
import csv
import io
import math
import statistics
import zipfile
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from xml.parsers import expat

IST = timezone(timedelta(hours=5, minutes=30))


def number(value, fallback=None):
    if value in ("", None):
        return fallback
    n = float(value)
    if not math.isfinite(n) or n < 0:
        raise ValueError("Invalid number")
    return n


def stamp(value):
    return datetime.fromisoformat(value).astimezone(IST)


def distance(a, field, unit):
    factor = {"mi": 1.609344, "km": 1, "m": .001}.get(a.get(unit))
    if factor and a.get(field):
        return round(number(a[field]) * factor, 4)


def apple(stream):
    runs, sleep, hrv, rest = {}, defaultdict(list), defaultdict(list), {}
    current = None

    def start(tag, a):
        nonlocal current
        if tag == "Workout" and a.get("workoutActivityType") == "HKWorkoutActivityTypeRunning":
            dt = stamp(a["startDate"])
            current = dict(id="apple:" + dt.isoformat(), date=dt.date().isoformat(),
                           time=dt.strftime("%H:%M"), kind="run", title="Run",
                           km=distance(a, "totalDistance", "totalDistanceUnit"),
                           minutes=round(number(a["duration"]) * {"s": 1/60, "min": 1, "h": 60}[a["durationUnit"]], 3))
        elif current is not None and tag == "WorkoutStatistics":
            if a["type"].endswith("DistanceWalkingRunning"):
                current["km"] = distance(a, "sum", "unit") or current["km"]
            if a["type"] == "HKQuantityTypeIdentifierHeartRate" and a.get("average"):
                current["hr"] = round(number(a["average"]))
        elif current is not None and tag == "MetadataEntry" and a.get("key") == "HKIndoorWorkout":
            current["title"] = "Treadmill" if a["value"] == "1" else "Outdoor run"
        elif tag == "Record" and "Watch" in a.get("sourceName", ""):
            kind = a["type"].split("Identifier")[-1]
            if kind not in ("SleepAnalysis", "RestingHeartRate", "HeartRateVariabilitySDNN"):
                return
            t = stamp(a["startDate"])
            day = (t + timedelta(hours=6)).date().isoformat()
            if kind == "SleepAnalysis" and "Asleep" in a.get("value", ""):
                sleep[day].append((t, stamp(a["endDate"])))
            elif kind == "RestingHeartRate" and a.get("unit") == "count/min":
                rest[t.date().isoformat()] = number(a["value"])
            elif kind == "HeartRateVariabilitySDNN" and a.get("unit") == "ms":
                hrv[day].append((t, number(a["value"])))

    def end(tag):
        nonlocal current
        if tag == "Workout" and current:
            if current["km"] is not None:
                runs[current["id"]] = current
            current = None

    def reject(*_):
        raise ValueError("XML entities disabled")

    with zipfile.ZipFile(stream) as archive:
        files = [i for i in archive.infolist() if i.filename.split("/")[-1] == "export.xml"]
        if len(files) != 1 or files[0].file_size > 4 * 1024**3:
            raise ValueError("Expected a single Health export")
        with archive.open(files[0]) as xml:
            p = expat.ParserCreate()
            p.EntityDeclHandler = p.ExternalEntityRefHandler = reject
            p.StartElementHandler, p.EndElementHandler = start, end
            p.ParseFile(xml)
    recovery = []
    for day in sorted(sleep.keys() | rest.keys()):
        intervals = []
        for a, b in sorted(sleep[day]):
            if intervals and intervals[-1][1] >= a:
                intervals[-1][1] = max(intervals[-1][1], b)
            elif b > a:
                intervals.append([a, b])
        samples = [v for t, v in hrv[day] if any(a <= t < b for a, b in intervals)]
        recovery.append(dict(date=day, sleep=round(sum((b-a).total_seconds() for a,b in intervals)/60) or None,
                             hrv=round(statistics.median(samples)) if samples else None, rest=rest.get(day)))
    return list(runs.values()), recovery


def hevy(stream):
    with io.TextIOWrapper(stream, encoding="utf-8-sig", newline="") as text:
        return parse_hevy(csv.DictReader(text))


def parse_hevy(rows):
    workouts = {}
    for row in rows:
        begin, end = [datetime.strptime(row[k], "%d %b %Y, %H:%M") for k in ("start_time", "end_time")]
        key = "hevy:" + begin.isoformat()
        w = workouts.setdefault(key, dict(id=key, date=begin.date().isoformat(), kind="gym",
                                         time=begin.strftime("%H:%M"), title=row["title"][:80],
                                         minutes=round((end-begin).total_seconds()/60), sets=[]))
        w["sets"].append(dict(exercise=row["exercise_title"][:120], kg=number(row["weight_kg"]),
                              reps=number(row["reps"]), type=row["set_type"][:24]))
    return list(workouts.values()), []
