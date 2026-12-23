"""Fitlog single-user HTTP API and static files. Runs behind the Tailscale owner gate."""
import json
import csv
import os
import secrets
import socketserver
import sqlite3
import sys
import tempfile
import threading
from contextlib import closing
from datetime import date, datetime
from http.server import SimpleHTTPRequestHandler
from pathlib import Path
from xml.parsers.expat import ExpatError
from zipfile import BadZipFile

from imports import IST, apple, hevy, number
import training

DB = Path(os.environ.get("FITLOG_DATA", "/data")) / "fitlog.db"
LIMIT = 300 * 1024**2
import_lock = threading.Lock()


def connect():
    return sqlite3.connect(DB, timeout=15)


def init():
    with closing(connect()) as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS entries(id TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS recovery(day TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS plans(id TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS imports(source TEXT PRIMARY KEY, stamp TEXT NOT NULL);
        """)


def merge(db, source, entries, recovery):
    if not entries and not recovery:
        raise ValueError("Empty export")
    db.executemany("INSERT OR REPLACE INTO entries VALUES (?,?)", [(x["id"], json.dumps(x)) for x in entries])
    db.executemany("INSERT OR REPLACE INTO recovery VALUES (?,?)", [(x["date"], json.dumps(x)) for x in recovery])
    db.execute("INSERT OR REPLACE INTO imports VALUES (?,?)", (source, datetime.now(IST).isoformat()))


def race_goal():
    try:
        obj = json.loads(DB.with_name("race.json").read_text())
        return {"name": str(obj["name"])[:100], "date": date.fromisoformat(obj["date"]).isoformat(),
                "target": str(obj.get("target", ""))[:120]}
    except (OSError, KeyError, ValueError, TypeError):
        return None


def workouts(db):
    def rows(table):
        return [json.loads(r[0]) for r in db.execute("SELECT value FROM " + table)]
    entries = rows("entries")
    # Keep the user's distance when a device later reports the same outing.
    # Multiple same-day sessions stay separate until the user resolves them.
    imported = {}
    manual_counts = {}
    for e in entries:
        if not e["id"].startswith("manual:"):
            imported.setdefault((e["date"], e["kind"]), []).append(e)
        elif not e.get("separate"):
            key = e["date"], e["kind"]
            manual_counts[key] = manual_counts.get(key, 0) + 1
    hidden = set()
    for e in entries:
        if not e["id"].startswith("manual:"):
            continue
        matches = imported.get((e["date"], e["kind"]), [])
        if not matches or e.get("separate"):
            continue
        if len(matches) == 1 and manual_counts[e["date"], e["kind"]] == 1 and e.get("plan") and (e["kind"] == "gym" or
                abs(matches[0]["km"] - e["km"]) <= max(.5, .15 * e["km"])):
            other = matches[0]
            e["device"] = other["id"]
            e["deviceKm"] = other.get("km")
            for k in ("hr", "time", "minutes", "sets"):
                if not e.get(k) and other.get(k):
                    e[k] = other[k]
            hidden.add(other["id"])
        else:
            e["review"] = True
    return [e for e in entries if e["id"] not in hidden]


def state(db):
    def rows(table):
        return [json.loads(r[0]) for r in db.execute("SELECT value FROM " + table)]
    entries = workouts(db)
    today = datetime.now(IST).date().isoformat()
    return dict(today=today, running=training.running(entries, today), race=race_goal(), plans=rows("plans"),
                entries=entries, recovery=rows("recovery"),
                imports=dict(db.execute("SELECT source,stamp FROM imports")))


def bounded(value, maximum):
    n = number(value, 0)
    if n > maximum:
        raise ValueError()
    return n


def edit(db, request):
    op = request["op"]
    ident = request.get("id", "")
    if op == "remove":
        if ident.startswith("plan:"):
            detach(db, ident)
            db.execute("DELETE FROM plans WHERE id=?", (ident,))
        elif ident.startswith("manual:"):
            db.execute("DELETE FROM entries WHERE id=?", (ident,))
        else:
            raise ValueError()
        return
    if op not in ("plan", "log"):
        raise ValueError()
    day = date.fromisoformat(request["date"]).isoformat()
    kind, title = request["kind"], request["title"].strip()
    if kind not in ("run", "gym") or not 0 < len(title) <= 80:
        raise ValueError()
    prefix = "plan:" if op == "plan" else "manual:"
    plan = request.get("plan")
    if plan and op == "log":
        r = db.execute("SELECT value FROM plans WHERE id=?", (plan,)).fetchone()
        if not r or any(json.loads(r[0])[k] != request[k] for k in ("date","kind")):
            raise ValueError()
        ident = "manual:" + plan
    elif not ident:
        ident = prefix + secrets.token_hex(12)
    if not ident.startswith(prefix):
        raise ValueError()
    item = dict(id=ident, date=day, title=title, kind=kind, note=request.get("note", "").strip()[:300],
                minutes=bounded(request.get("minutes"), 1440), plan=plan, separate=bool(request.get("separate")))
    if kind == "run":
        item["km"] = bounded(request["km"], 500)
        if not item["km"]:
            raise ValueError()
        if op == "plan" and request.get("maxKm"):
            item["maxKm"] = bounded(request["maxKm"], 500)
            if item["maxKm"] < item["km"]:
                raise ValueError()
    if op == "log" and day > datetime.now(IST).date().isoformat():
        raise ValueError()
    table = "plans" if op == "plan" else "entries"
    if op == "plan":
        linked = db.execute("SELECT value FROM entries WHERE id=?", ("manual:" + ident,)).fetchone()
        if linked and any(json.loads(linked[0])[k] != item[k] for k in ("date","kind")):
            detach(db, ident)
    db.execute(f"INSERT OR REPLACE INTO {table} VALUES (?,?)", (ident, json.dumps(item)))


def detach(db, plan):
    linked = db.execute("SELECT value FROM entries WHERE id=?", ("manual:" + plan,)).fetchone()
    if linked:
        record = json.loads(linked[0])
        record.update(plan=None, id="manual:" + secrets.token_hex(12))
        db.execute("UPDATE entries SET id=?,value=? WHERE id=?",
                   (record["id"], json.dumps(record), "manual:" + plan))


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args):
        super().__init__(*args, directory="out")

    def log_message(self, *_):
        pass

    def list_directory(self, path):
        self.send_error(404)

    def end_headers(self):
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        super().end_headers()

    def parse_request(self):
        if not super().parse_request():
            return False
        host = self.headers.get("Host", "")
        if host not in os.environ["FITLOG_HOSTS"].split(",") or self.headers.get("Origin", "http://" + host) != "http://" + host:
            self.send_error(403)
            return False
        return True

    def reply(self, result, status=200):
        body = json.dumps(result).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/workouts":
            with closing(connect()) as db:
                self.reply({"entries": training.references(workouts(db))})
        elif self.path == "/api/state":
            with closing(connect()) as db:
                db.execute("BEGIN")
                self.reply(state(db))
        elif self.path == "/health":
            self.reply({"status":"ok"})
        else:
            super().do_GET()

    def do_POST(self):
        if self.path == "/api/workouts/query":
            if self.headers.get("X-Workout-Read") != "1":
                return self.send_error(403)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 1024**2:
                    raise ValueError()
                request = json.loads(self.rfile.read(size))
                with closing(connect()) as db:
                    return self.reply(training.query(workouts(db), request))
            except (ValueError, KeyError, TypeError, OverflowError):
                return self.reply({"error": "Check workout IDs and distance filters."}, 400)
        if self.headers.get("X-Fitlog") != "1":
            return self.send_error(403)
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= LIMIT:
                return self.reply({"error":"Upload limit: 300 MB."}, 413)
            if self.path == "/api/edit" and size <= 4096:
                with closing(connect()) as db, db:
                    edit(db, json.loads(self.rfile.read(size)))
                return self.reply({"ok":True})
            if self.path not in ("/api/apple", "/api/hevy"):
                return self.send_error(404)
            source = self.path.split("/")[-1]
            if not import_lock.acquire(blocking=False):
                return self.reply({"error":"An import is already running."}, 409)
            try:
                with tempfile.TemporaryFile() as file:
                    while size:
                        chunk = self.rfile.read(min(1024**2, size))
                        if not chunk:
                            raise ValueError()
                        file.write(chunk)
                        size -= len(chunk)
                    file.seek(0)
                    entries, recovery = (apple if source == "apple" else hevy)(file)
                with closing(connect()) as db, db:
                    merge(db, source, entries, recovery)
                self.reply(dict(sessions=len(entries), days=len(recovery)))
            finally:
                import_lock.release()
        except (KeyError, ValueError, TypeError, AttributeError, BadZipFile, ExpatError, OverflowError, RuntimeError, csv.Error):
            self.reply({"error":"Check the date, fields or export format. No changes saved."}, 400)


class Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True

    def get_request(self):
        sock, _ = super().get_request()
        sock.settimeout(120)
        return sock, ("local", 0)


if __name__ == "__main__":
    os.umask(0o077)
    init()
    if sys.argv[1:] == ["seed"]:
        with closing(connect()) as db, db:
            data = json.load(sys.stdin)
            if db.execute("SELECT count(*) FROM entries").fetchone()[0]:
                sys.exit("Database already seeded")
            for src in ("apple", "hevy"):
                merge(db, src, *data[src])
            for item in data["schedule"]:
                edit(db, item)
    else:
        path = Path(os.getenv("FITLOG_SOCKET", "/run/fitlog/web.sock"))
        path.unlink(missing_ok=True)
        with Server(str(path), Handler) as server:
            server.serve_forever()
