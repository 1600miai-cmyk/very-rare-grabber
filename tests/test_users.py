"""ACTIVE USERS client, against a tiny stand-in for counter/worker.js."""
import http.server
import json
import threading

import pytest

from media_downloader import users


class _Counter(http.server.BaseHTTPRequestHandler):
    ids: set = set()

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        (self.ids.add if self.path == "/hello" else self.ids.discard)(body["id"])
        out = json.dumps({"active": len(self.ids)}).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


@pytest.fixture
def counter(monkeypatch):
    _Counter.ids = {"someone-else"}
    srv = http.server.HTTPServer(("127.0.0.1", 0), _Counter)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(users, "URL", f"http://127.0.0.1:{srv.server_port}")
    yield _Counter
    srv.shutdown()


def test_id_is_stable_and_anonymous():
    a, b = users.user_id(), users.user_id()
    assert a == b and len(a) == 32 and int(a, 16) >= 0


def test_counts_a_computer_once_and_uninstall_removes_it(counter):
    assert users.hello() == 2
    assert users.hello() == 2           # reinstall / second start: same computer
    assert users.bye() == 1


def test_offline_or_off_gives_none(monkeypatch):
    monkeypatch.setattr(users, "URL", "")
    assert not users.enabled() and users.hello() is None
    monkeypatch.setattr(users, "URL", "http://127.0.0.1:9")
    assert users.hello() is None
