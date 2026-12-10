"""Tests for the dashboard backend. Run: python3 -m pytest factory/dashboard/backend"""

import http.client
import json
import threading
import time
from pathlib import Path

import pytest

import server
import sim


@pytest.fixture()
def data(tmp_path: Path) -> Path:
    job = tmp_path / "jobs" / "001-demo"
    (job / "round-1").mkdir(parents=True)
    (job / "job.json").write_text(json.dumps({"id": "001-demo", "stage": "build"}))
    (job / "issue.md").write_text("# Demo\n\nbody\n")
    (job / "round-1" / "checks.md").write_text("GATE: PASS\n\nok\n")
    (job / "notes.txt").write_text("not served")
    (tmp_path / "jobs" / "bad").mkdir()
    (tmp_path / "jobs" / "bad" / "job.json").write_text("{not json")
    (tmp_path / "loop").mkdir()
    (tmp_path / "loop" / "evals.json").write_text(json.dumps({"passed": 1, "total": 2}))
    (tmp_path / "retro").mkdir()
    (tmp_path / "retro" / ".last").write_text("001-demo\n")
    (tmp_path / "secret.md").write_text("outside the job")
    return tmp_path


@pytest.fixture()
def srv(data: Path):
    s = server.make_server("127.0.0.1", 0, data)
    threading.Thread(target=s.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    yield s
    s.stop.set()
    s.shutdown()
    s.server_close()


def get(s, path: str, method: str = "GET"):
    c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=5)
    c.request(method, path)
    r = c.getresponse()
    body = r.read()
    c.close()
    return r, body


def test_jobs_skips_unparseable(srv):
    r, body = get(srv, "/api/jobs")
    assert r.status == 200
    assert json.loads(body) == {"jobs": [{"id": "001-demo", "stage": "build"}]}


def test_file_listing_has_first_lines_and_only_markdown(srv):
    _, body = get(srv, "/api/jobs/001-demo/files")
    files = json.loads(body)["files"]
    assert files == [
        {"path": "issue.md", "first": "# Demo"},
        {"path": "round-1/checks.md", "first": "GATE: PASS"},
    ]


def test_file_content_and_first_line(srv):
    r, body = get(srv, "/api/jobs/001-demo/files/round-1/checks.md")
    assert (r.status, body) == (200, b"GATE: PASS\n\nok\n")
    assert r.getheader("Content-Type").startswith("text/plain")
    _, first = get(srv, "/api/jobs/001-demo/files/round-1/checks.md?first=1")
    assert first == b"GATE: PASS"


@pytest.mark.parametrize("path", [
    "/api/jobs/001-demo/files/../../secret.md",
    "/api/jobs/001-demo/files/%2e%2e/%2e%2e/secret.md",
    "/api/jobs/001-demo/files/..%2f..%2fsecret.md",
    "/api/jobs/001-demo/files/notes.txt",
    "/api/jobs/001-demo/files/job.json",
    "/api/jobs/..%2f/files/issue.md",
    "/api/jobs/missing/files/issue.md",
    "/nope",
    "/factory/config.json",
])
def test_rejects_traversal_and_unlisted(srv, path):
    r, _ = get(srv, path)
    assert r.status == 404


def test_symlink_escape_is_rejected(srv, data: Path):
    (data / "jobs" / "001-demo" / "link.md").symlink_to(data / "secret.md")
    r, _ = get(srv, "/api/jobs/001-demo/files/link.md")
    assert r.status == 404
    _, body = get(srv, "/api/jobs/001-demo/files")
    assert "link.md" not in [f["path"] for f in json.loads(body)["files"]]


def test_loop(srv):
    _, body = get(srv, "/api/loop")
    assert json.loads(body) == {"evals": {"passed": 1, "total": 2}, "triage": None, "retro_seen": ["001-demo"]}


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE", "PATCH"])
def test_read_only(srv, method):
    r, _ = get(srv, "/api/jobs", method)
    assert r.status == 405


def test_frontend_and_headers(srv):
    r, body = get(srv, "/")
    assert r.status == 200 and b"Software factory" in body
    assert r.getheader("X-Content-Type-Options") == "nosniff"
    assert "frame-ancestors 'none'" in r.getheader("Content-Security-Policy")
    assert "unsafe-inline" not in r.getheader("Content-Security-Policy").split("style-src")[0]
    assert get(srv, "/healthz")[1] == b"ok\n"


def test_sse_reports_change(srv, data: Path):
    stop = threading.Event()
    threading.Thread(target=srv.watcher.run, args=(stop,), daemon=True).start()
    c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
    c.request("GET", "/api/events")
    r = c.getresponse()
    assert r.getheader("Content-Type").startswith("text/event-stream")
    assert b"event: hello" in r.fp.readline() + r.fp.readline()
    r.fp.readline()
    (data / "jobs" / "001-demo" / "job.json").write_text(json.dumps({"id": "001-demo", "stage": "gate"}))
    deadline, seen = time.time() + 5, b""
    while time.time() < deadline and b"event: change" not in seen:
        seen += r.fp.readline()
    stop.set()
    c.close()
    assert b"event: change" in seen


def test_sim_refuses_real_jobs(data: Path):
    with pytest.raises(SystemExit):
        sim.prepare(data)
    assert (data / "jobs" / "001-demo" / "job.json").exists()


def test_sim_resets_its_own_data(tmp_path: Path):
    sim.prepare(tmp_path)
    s = sim.Sim(tmp_path, __import__("random").Random(1))
    s.tick()
    sim.prepare(tmp_path)  # marker present: allowed, wipes
    assert not (tmp_path / "jobs").exists()  # wiped; Sim recreates it on start
