#!/usr/bin/env python3
"""Factory dashboard backend: a read-only JSON API over the factory's job files,
a Server-Sent Events stream that says when they change, and the static frontend.

bin/job stays the only writer of job state. This server never writes to it.

Data directory layout (--data):
    jobs/<job-id>/job.json, *.md, round-<n>/*.md
    loop/evals.json, loop/triage.json
    retro/.last

Routes (GET only):
    /healthz                         liveness
    /api/jobs                        {"jobs": [job.json, ...]}
    /api/jobs/<id>/files             {"files": [{"path", "first"}, ...]}
    /api/jobs/<id>/files/<path>      the markdown file (?first=1: first line only)
    /api/loop                        {"evals", "triage", "retro_seen"}
    /api/events                      SSE: "change" whenever the data changes
    /, /app.js, ...                  the frontend

Usage: python3 server.py [--host 127.0.0.1] [--port 8000] [--data DIR] [--demo]
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import random
import re
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

log = logging.getLogger("dashboard")

HERE = Path(__file__).resolve().parent
DEFAULT_DATA = HERE.parent.parent  # factory/
DEFAULT_FRONTEND = HERE.parent / "frontend"

JOB_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
MAX_FILE_BYTES = 1024 * 1024
MAX_FILES_PER_JOB = 500
MAX_SSE_CLIENTS = 50
SSE_KEEPALIVE_S = 15.0

# Static frontend files and their content types. Nothing else is served.
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/theme.js": ("theme.js", "text/javascript; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
}

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; "
        "frame-ancestors 'none'; base-uri 'self'; object-src 'none'; form-action 'none'"
    ),
}


def safe_join(base: Path, rel: str, suffixes: tuple[str, ...] = (".md",)) -> Path | None:
    """Resolve rel under base, or None if it escapes base or is not an allowed file type."""
    if not rel or "\x00" in rel or "\\" in rel or rel.startswith("/"):
        return None
    parts = rel.split("/")
    if any(p in ("", ".", "..") or p.startswith(".") for p in parts):
        return None
    target = base.joinpath(*parts)
    if target.suffix not in suffixes:
        return None
    try:
        resolved = target.resolve(strict=True)
        resolved.relative_to(base.resolve())
    except (OSError, ValueError):
        return None
    return resolved if resolved.is_file() else None


def first_line(path: Path) -> str:
    with path.open("rb") as f:
        head = f.read(1024)
    return head.decode("utf-8", "replace").split("\n", 1)[0].strip()


def read_json(path: Path) -> object | None:
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return None


class Watcher:
    """Polls file mtimes and bumps a version number whenever the data changes."""

    def __init__(self, data: Path, interval: float = 0.5) -> None:
        self.data, self.interval = data, interval
        self.version = 0
        self._cond = threading.Condition()
        self._sig = self._signature()

    def _signature(self) -> int:
        entries: list[tuple[str, int, int]] = []
        for top in ("jobs", "loop"):
            for root, _dirs, files in os.walk(self.data / top):
                for name in files:
                    p = os.path.join(root, name)
                    try:
                        st = os.stat(p)
                    except OSError:
                        continue
                    entries.append((p, st.st_mtime_ns, st.st_size))
        last = self.data / "retro" / ".last"
        try:
            st = last.stat()
            entries.append((str(last), st.st_mtime_ns, st.st_size))
        except OSError:
            pass
        entries.sort()
        return hash(tuple(entries))

    def check(self) -> bool:
        sig = self._signature()
        if sig == self._sig:
            return False
        self._sig = sig
        with self._cond:
            self.version += 1
            self._cond.notify_all()
        return True

    def run(self, stop: threading.Event) -> None:
        while not stop.wait(self.interval):
            try:
                self.check()
            except Exception:  # keep watching whatever happens to one scan
                log.exception("watch scan failed")

    def wait(self, since: int, timeout: float) -> int:
        with self._cond:
            self._cond.wait_for(lambda: self.version != since, timeout)
            return self.version


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, addr: tuple[str, int], data: Path, frontend: Path) -> None:
        super().__init__(addr, Handler)
        self.data, self.frontend = data, frontend
        self.watcher = Watcher(data)
        self.sse_slots = threading.BoundedSemaphore(MAX_SSE_CLIENTS)
        self.stop = threading.Event()


class Handler(BaseHTTPRequestHandler):
    server: Server
    protocol_version = "HTTP/1.1"
    server_version = "factory-dashboard"
    sys_version = ""

    def log_message(self, fmt: str, *args: object) -> None:
        log.debug("%s %s", self.address_string(), fmt % args)

    # ---- responses ----------------------------------------------------------

    def _send(self, status: int, body: bytes, ctype: str, cache: str = "no-store") -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        for k, v in SECURITY_HEADERS.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj: object, status: int = 200) -> None:
        self._send(status, json.dumps(obj).encode(), "application/json; charset=utf-8")

    def _error(self, status: HTTPStatus) -> None:
        self._json({"error": status.phrase}, status)

    def _method_not_allowed(self) -> None:
        self.send_response(405)
        self.send_header("Allow", "GET")
        body = b'{"error": "Method Not Allowed"}'
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for k, v in SECURITY_HEADERS.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = _method_not_allowed

    # ---- routing ------------------------------------------------------------

    def do_GET(self) -> None:
        url = urlsplit(self.path)
        path = unquote(url.path)
        query = parse_qs(url.query)
        try:
            if path == "/healthz":
                return self._send(200, b"ok\n", "text/plain; charset=utf-8")
            if path in STATIC:
                return self._static(path)
            if path == "/api/jobs":
                return self._jobs()
            if path == "/api/loop":
                return self._loop()
            if path == "/api/events":
                return self._events()
            m = re.fullmatch(r"/api/jobs/([^/]+)/files(?:/(.*))?", path)
            if m:
                return self._job_files(m.group(1), m.group(2) or "", "first" in query)
            self._error(HTTPStatus.NOT_FOUND)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception:
            log.exception("request failed: %s", self.path)
            self._error(HTTPStatus.INTERNAL_SERVER_ERROR)

    # ---- handlers -----------------------------------------------------------

    def _static(self, path: str) -> None:
        name, ctype = STATIC[path]
        try:
            body = (self.server.frontend / name).read_bytes()
        except OSError:
            return self._error(HTTPStatus.NOT_FOUND)
        self._send(200, body, ctype, cache="no-cache")

    def _jobs(self) -> None:
        jobs_dir = self.server.data / "jobs"
        jobs = []
        try:
            ids = sorted(p.name for p in jobs_dir.iterdir() if p.is_dir() and JOB_ID.match(p.name))
        except OSError:
            ids = []
        for jid in ids:
            job = read_json(jobs_dir / jid / "job.json")
            if isinstance(job, dict):
                jobs.append(job)
        self._json({"jobs": jobs})

    def _job_dir(self, jid: str) -> Path | None:
        if not JOB_ID.match(jid):
            return None
        d = self.server.data / "jobs" / jid
        return d if d.is_dir() else None

    def _job_files(self, jid: str, rel: str, first_only: bool) -> None:
        job_dir = self._job_dir(jid)
        if job_dir is None:
            return self._error(HTTPStatus.NOT_FOUND)
        if rel == "":
            return self._json({"files": self._list(job_dir)})
        target = safe_join(job_dir, rel)
        if target is None:
            return self._error(HTTPStatus.NOT_FOUND)
        if first_only:
            return self._send(200, first_line(target).encode(), "text/plain; charset=utf-8")
        if target.stat().st_size > MAX_FILE_BYTES:
            return self._error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        self._send(200, target.read_bytes(), "text/plain; charset=utf-8")

    @staticmethod
    def _list(job_dir: Path) -> list[dict[str, str]]:
        out: list[dict[str, str]] = []
        for p in sorted(job_dir.rglob("*.md")):
            rel = p.relative_to(job_dir).as_posix()
            if safe_join(job_dir, rel) is None:
                continue
            out.append({"path": rel, "first": first_line(p)})
            if len(out) >= MAX_FILES_PER_JOB:
                break
        return out

    def _loop(self) -> None:
        data = self.server.data
        try:
            seen = (data / "retro" / ".last").read_text("utf-8").split()
        except OSError:
            seen = []
        self._json({
            "evals": read_json(data / "loop" / "evals.json"),
            "triage": read_json(data / "loop" / "triage.json"),
            "retro_seen": seen,
        })

    def _events(self) -> None:
        srv = self.server
        if not srv.sse_slots.acquire(blocking=False):
            return self._error(HTTPStatus.SERVICE_UNAVAILABLE)
        try:
            self.close_connection = True
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.send_header("X-Accel-Buffering", "no")  # tell nginx not to buffer the stream
            for k, v in SECURITY_HEADERS.items():
                self.send_header(k, v)
            self.end_headers()
            seen = srv.watcher.version
            self.wfile.write(f"retry: 2000\nevent: hello\ndata: {seen}\n\n".encode())
            self.wfile.flush()
            while not srv.stop.is_set():
                now = srv.watcher.wait(seen, SSE_KEEPALIVE_S)
                if now != seen:
                    seen = now
                    self.wfile.write(f"event: change\ndata: {seen}\n\n".encode())
                else:
                    self.wfile.write(b": keepalive\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass
        finally:
            srv.sse_slots.release()


def make_server(host: str, port: int, data: Path, frontend: Path = DEFAULT_FRONTEND) -> Server:
    return Server((host, port), data.resolve(), frontend.resolve())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--host", default="127.0.0.1", help="address to bind (0.0.0.0 in a container)")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--data", type=Path, default=Path(os.environ.get("FACTORY_DATA", DEFAULT_DATA)),
                    help="directory holding jobs/, loop/, retro/ (default: factory/)")
    ap.add_argument("--demo", action="store_true", help="fill --data with simulated jobs that advance on their own")
    ap.add_argument("--interval", type=float, default=3.0, help="demo: seconds between simulated steps")
    ap.add_argument("--seed", type=int, default=None, help="demo: random seed")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()
    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO, format="%(asctime)s %(message)s")

    if a.demo:
        import sim  # sibling module

        sim.start(a.data, random.Random(a.seed), a.interval)

    srv = make_server(a.host, a.port, a.data)
    threading.Thread(target=srv.watcher.run, args=(srv.stop,), daemon=True).start()
    log.info("serving %s on http://%s:%d/ (data: %s)", srv.frontend, a.host, a.port, srv.data)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.stop.set()
        srv.server_close()


if __name__ == "__main__":
    main()
