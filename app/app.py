#!/usr/bin/env python3
"""Hangtervanaf University - web tier demo app (read-only). Motto: "Hangt ervan af." ("It depends.")

Endpoints
  /                 Which server answered (instance ID, Name tag, AZ, IPs), a
                    read-only check of the PostgreSQL database, and the rows of
                    the table 'students' once it exists (see sql/students.sql).
  /varz             Instance metadata, process and system parameters, settings.
                    Add ?format=json for JSON.
  /healthz          200 while the app runs (use this for the ALB health check).
  /healthz?db=1     Also checks the database: 200 if reachable, 503 if not.
  /burn?ms=200      Uses about <ms> milliseconds of CPU time (max 2000), to
                    generate load for scaling and CPU credit experiments.

Database settings are read from /etc/studentapp.env on every request, so a
wrong value can be fixed there (through the bastion host) without a restart.

Runs one worker process per vCPU, so /burn can use all CPUs of the instance.
Only uses the Python standard library and psycopg2. Works with Python 3.9 and later
(the system Python on Amazon Linux 2023 is 3.9).
"""
import html
import json
import multiprocessing
import os
import platform
import signal
import socket
import sys
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn
from urllib.parse import parse_qs, urlparse

import psycopg2

APP_VERSION = "1.3"
ENV_FILE = os.environ.get("APP_ENV_FILE", "/etc/studentapp.env")
PORT = int(os.environ.get("APP_PORT", "80"))
WORKERS = int(os.environ.get("APP_WORKERS", "0")) or os.cpu_count() or 1
BURN_MAX_MS = 2000
MAX_RECORDS = 50          # max. student records shown on the home page
STARTED = time.time()

# Counters shared by all worker processes
REQUESTS = multiprocessing.Value("L", 0)
BURNS = multiprocessing.Value("L", 0)


# ---------------------------------------------------------------- settings
def read_settings():
    s = {"DB_HOST": "", "DB_PORT": "5432", "DB_NAME": "", "DB_USER": "", "DB_PASSWORD": ""}
    try:
        with open(ENV_FILE) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    s[key.strip()] = value.strip().strip('"').strip("'")
    except OSError:
        pass
    return s


# ---------------------------------------------------------------- metadata (IMDSv2)
def imds(path):
    """Return the metadata value, or None if it doesn't exist or IMDS is unreachable."""
    try:
        req = urllib.request.Request("http://169.254.169.254/latest/api/token", method="PUT",
                                     headers={"X-aws-ec2-metadata-token-ttl-seconds": "300"})
        token = urllib.request.urlopen(req, timeout=1).read().decode()
        req = urllib.request.Request("http://169.254.169.254/latest/meta-data/" + path,
                                     headers={"X-aws-ec2-metadata-token": token})
        return urllib.request.urlopen(req, timeout=1).read().decode()
    except Exception:
        return None


def load_metadata():
    md = {}
    for key, path in [("instance-id", "instance-id"), ("instance-type", "instance-type"),
                      ("ami-id", "ami-id"), ("availability-zone", "placement/availability-zone"),
                      ("region", "placement/region"), ("local-hostname", "local-hostname"),
                      ("local-ipv4", "local-ipv4"), ("public-ipv4", "public-ipv4"),
                      ("security-groups", "security-groups")]:
        md[key] = imds(path)
    tag_keys = imds("tags/instance")
    if tag_keys is None:
        md["tags"] = None  # tags in instance metadata not enabled (or not on EC2)
    else:
        md["tags"] = {k: imds("tags/instance/" + k) for k in tag_keys.split("\n") if k}
    return md


def name_tag(md):
    if md["tags"] is None:
        return "(not available: turn on 'Allow tags in metadata')"
    return md["tags"].get("Name") or "(instance has no Name tag)"


def show(value, missing="none"):
    return missing if value is None else value


# ---------------------------------------------------------------- database
def not_configured(s):
    """True while the settings are empty or still contain <placeholders>."""
    return any(not s[k] or ("<" in s[k] and ">" in s[k])
               for k in ("DB_HOST", "DB_NAME", "DB_USER", "DB_PASSWORD"))


def db_connect():
    s = read_settings()
    return psycopg2.connect(host=s["DB_HOST"], port=s["DB_PORT"], dbname=s["DB_NAME"],
                            user=s["DB_USER"], password=s["DB_PASSWORD"], connect_timeout=3)


def db_check(details=True):
    """Read-only database check. Raises an exception when the database can't be used."""
    t0 = time.perf_counter()
    conn = db_connect()
    try:
        conn.set_session(readonly=True)
        with conn.cursor() as cur:
            cur.execute("SELECT version(), current_database(), current_user, inet_server_addr()")
            version, db, user, addr = cur.fetchone()
            info = {"connected": True, "server": version.split(" on ")[0].split(",")[0],
                    "database": db, "user": user, "server_ip": str(addr)}
            if details:
                cur.execute("SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid()")
                row = cur.fetchone()
                info["ssl"] = bool(row and row[0])
                cur.execute("""SELECT table_schema, count(*) FROM information_schema.tables
                               GROUP BY table_schema ORDER BY table_schema""")
                info["tables_per_schema"] = cur.fetchall()
                cur.execute("SELECT to_regclass('public.students') IS NOT NULL")
                if cur.fetchone()[0]:
                    cur.execute("SELECT * FROM public.students ORDER BY 1 LIMIT %s", (MAX_RECORDS,))
                    info["students"] = ([d[0] for d in cur.description], cur.fetchall())
                else:
                    info["students"] = None
    finally:
        conn.close()
    info["latency_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    return info


# ---------------------------------------------------------------- system info
def system_info():
    mem = {}
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":", 1)
                if k in ("MemTotal", "MemAvailable"):
                    mem[k] = f"{int(v.split()[0]) // 1024} MiB"
    except OSError:
        pass
    try:
        load = " / ".join(f"{x:.2f}" for x in os.getloadavg())
    except OSError:
        load = "unknown"
    up = int(time.time() - STARTED)
    return {
        "app-version": APP_VERSION,
        "app-uptime": f"{up // 3600}h {up % 3600 // 60}m {up % 60}s",
        "workers": WORKERS,
        "worker-pid": os.getpid(),
        "requests-served": REQUESTS.value,
        "burn-requests": BURNS.value,
        "python": platform.python_version(),
        "os": platform.platform(),
        "hostname": socket.gethostname(),
        "cpus": os.cpu_count(),
        "load-average (1/5/15 min)": load,
        "memory-total": mem.get("MemTotal", "unknown"),
        "memory-available": mem.get("MemAvailable", "unknown"),
    }


# ---------------------------------------------------------------- HTML
CSS = """body{font-family:system-ui,sans-serif;max-width:52em;margin:2em auto;padding:0 1em;color:#232f3e}
h1{margin-bottom:0}.sub{color:#666;margin-top:.2em}table{border-collapse:collapse;margin:.5em 0 1.5em}
th,td{padding:.25em 1.2em .25em 0;text-align:left;vertical-align:top}th{font-weight:normal;color:#555}
.ok{color:#1a7f37;font-weight:bold}.bad{color:#c62828;font-weight:bold}
.records td,.records th{border-bottom:1px solid #ddd;padding-right:1.5em}
.warn{color:#8a6d00;background:#fff8c5;border:1px solid #e6c200;padding:.5em .8em;font-weight:bold}nav a{margin-right:1em}
code{background:#f3f3f3;padding:0 .3em}"""


def page(title, body):
    return (f'<!DOCTYPE html><html><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
            f'<style>{CSS}</style></head><body><h1>Hangtervanaf University</h1>'
            f'<p class="sub">{html.escape(title)}</p>'
            '<nav><a href="/">Home</a><a href="/varz">/varz</a><a href="/healthz">/healthz</a>'
            '<a href="/healthz?db=1">/healthz?db=1</a><a href="/burn?ms=200">/burn?ms=200</a></nav>'
            f'{body}<p class="sub"><i>Hangt ervan af.</i> It depends.</p></body></html>')


def table(rows):
    return "<table>" + "".join(
        f"<tr><th>{html.escape(str(k))}</th><td>{html.escape(str(v))}</td></tr>" for k, v in rows
    ) + "</table>"


def student_table(students):
    if students is None:
        return ('<p class="warn">No student records yet</p><p>Load them from the bastion host:<br>'
                '<code>psql -h &lt;RDS-endpoint&gt; -U postgres -d studentdb -f students.sql</code></p>')
    columns, rows = students
    if not rows:
        return "<p>The table <code>students</code> exists but is empty.</p>"
    head = "".join(f"<th><b>{html.escape(str(c))}</b></th>" for c in columns)
    body = "".join("<tr>" + "".join(f"<td>{html.escape(str(v))}</td>" for v in r) + "</tr>"
                   for r in rows)
    return f'<table class="records"><tr>{head}</tr>{body}</table>'


# ---------------------------------------------------------------- HTTP handler
class Handler(BaseHTTPRequestHandler):
    server_version = "StudentApp/" + APP_VERSION

    def send(self, code, body, ctype="text/html; charset=utf-8"):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, code, obj):
        self.send(code, json.dumps(obj, indent=2, default=str) + "\n", "application/json")

    def do_GET(self):
        with REQUESTS.get_lock():
            REQUESTS.value += 1
        url = urlparse(self.path)
        query = parse_qs(url.query)
        route = {"/": self.home, "/varz": self.varz, "/healthz": self.healthz,
                 "/burn": self.burn}.get(url.path.rstrip("/") or "/")
        if route is None:
            return self.send(404, page("Not found", "<p>This page doesn't exist. Does it ever? It depends.</p>"))
        try:
            route(query)
        except BrokenPipeError:
            pass

    # /
    def home(self, query):
        md = self.server.metadata
        server = table([("Instance ID", show(md["instance-id"], "unknown")),
                        ("Name tag", name_tag(md)),
                        ("Availability Zone", show(md["availability-zone"], "unknown")),
                        ("Private IP", show(md["local-ipv4"], "unknown")),
                        ("Public IP", show(md["public-ipv4"], "none"))])
        s = read_settings()
        if not_configured(s):
            db = ('<p class="warn">Database not configured yet</p>'
                  + table([("DB_HOST", s["DB_HOST"] or "(empty)"),
                           ("DB_NAME", s["DB_NAME"] or "(empty)"),
                           ("DB_USER", s["DB_USER"] or "(empty)")])
                  + "<p>The web tier works. When your RDS database exists, put its endpoint and "
                    "password in the launch template (new version + instance refresh), or for a "
                    f"quick test in <code>{html.escape(ENV_FILE)}</code> on this server.</p>")
            return self.send(200, page("Student records POC", "<h2>Web server</h2>" + server
                                       + "<h2>Database</h2>" + db))
        try:
            info = db_check()
            rows = [("Status", "Connected"), ("Server", info["server"]),
                    ("Database", info["database"]), ("Connected as", info["user"]),
                    ("Database IP", info["server_ip"]),
                    ("Encrypted (SSL)", "yes" if info["ssl"] else "no"),
                    ("Query time", f'{info["latency_ms"]} ms')]
            db = ('<p class="ok">Connected</p>' + table(rows[1:])
                  + "<h3>information_schema: tables per schema</h3>"
                  + table(info["tables_per_schema"]))
            records = "<h2>Student records</h2>" + student_table(info["students"])
            code = 200
        except Exception as e:
            s = read_settings()
            db = ('<p class="bad">Cannot connect to the database</p>'
                  + table([("DB_HOST", s["DB_HOST"]), ("DB_PORT", s["DB_PORT"]),
                           ("DB_NAME", s["DB_NAME"]), ("DB_USER", s["DB_USER"]),
                           ("Error", str(e).strip())])
                  + f"<p>Check <code>db-sg</code>, the RDS endpoint and the password in "
                    f"<code>{html.escape(ENV_FILE)}</code>.</p>")
            code = 500
            records = ""
        self.send(code, page("Student records POC", records + "<h2>Web server</h2>" + server
                             + "<h2>Database</h2>" + db))

    # /varz
    def varz(self, query):
        md = self.server.metadata
        s = read_settings()
        settings = {"env-file": ENV_FILE, "DB_HOST": s["DB_HOST"], "DB_PORT": s["DB_PORT"],
                    "DB_NAME": s["DB_NAME"], "DB_USER": s["DB_USER"],
                    "DB_PASSWORD": "******** (set)" if s["DB_PASSWORD"] else "(not set)"}
        metadata = {k: show(v) for k, v in md.items() if k != "tags"}
        tags = md["tags"]
        data = {"instance-metadata": metadata,
                "tags": tags if tags is not None else "not available: turn on 'Allow tags in metadata'",
                "system": system_info(), "settings": settings}
        if query.get("format") == ["json"]:
            return self.send_json(200, data)
        tag_html = (table(sorted(tags.items())) if tags else
                    f"<p>{html.escape(str(data['tags']) if tags is None else '(no tags)')}</p>")
        body = ("<h2>Instance metadata</h2>" + table(metadata.items())
                + "<h2>Tags (from instance metadata)</h2>" + tag_html
                + "<h2>System and app</h2>" + table(data["system"].items())
                + "<h2>Settings</h2>" + table(settings.items())
                + '<p><a href="/varz?format=json">As JSON</a></p>')
        self.send(200, page("/varz", body))

    # /healthz
    def healthz(self, query):
        result = {"status": "ok", "instance-id": self.server.metadata["instance-id"]}
        if query.get("db") == ["1"]:
            if not_configured(read_settings()):
                result["status"] = "fail"
                result["db"] = {"status": "not configured"}
                return self.send_json(503, result)
            try:
                info = db_check(details=False)
                result["db"] = {"status": "ok", "latency_ms": info["latency_ms"]}
            except Exception as e:
                result["status"] = "fail"
                result["db"] = {"status": "fail", "error": str(e).strip()}
                return self.send_json(503, result)
        self.send_json(200, result)

    # /burn
    def burn(self, query):
        try:
            ms = int(query.get("ms", ["200"])[0])
        except ValueError:
            ms = 200
        ms = max(1, min(ms, BURN_MAX_MS))
        with BURNS.get_lock():
            BURNS.value += 1
        wall0, cpu0 = time.perf_counter(), time.thread_time()
        x = 0
        while (time.thread_time() - cpu0) * 1000 < ms:  # CPU time, not wall time
            for i in range(10000):
                x += i * i
        wall = (time.perf_counter() - wall0) * 1000
        md = self.server.metadata
        self.send_json(200, {"cpu_ms": ms, "wall_ms": round(wall, 1),
                             "instance-id": md["instance-id"],
                             "availability-zone": md["availability-zone"],
                             "worker-pid": os.getpid()})

    def log_message(self, fmt, *args):
        pass  # quiet: keeps the journal small during load tests


class Server(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    request_queue_size = 128


# ---------------------------------------------------------------- main: pre-fork workers
def main():
    metadata = load_metadata()
    server = Server(("0.0.0.0", PORT), Handler)
    server.metadata = metadata
    children = []
    for _ in range(WORKERS):
        pid = os.fork()
        if pid == 0:
            signal.signal(signal.SIGTERM, lambda *a: os._exit(0))
            server.serve_forever()
            os._exit(0)
        children.append(pid)
    print(f"Listening on port {PORT} with {WORKERS} workers", flush=True)

    def stop(*_):
        for c in children:
            try:
                os.kill(c, signal.SIGTERM)
            except ProcessLookupError:
                pass
        sys.exit(0)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    os.wait()   # if any worker dies, stop all; systemd restarts the service
    print("A worker stopped, exiting", flush=True)
    stop()


if __name__ == "__main__":
    main()
