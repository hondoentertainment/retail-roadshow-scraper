"""Runs the Vercel function against a stand-in for the Modal backend."""

import http.client
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from api.index import MAX_BODY_BYTES, handler, status_address


def serve(handler_class):
    server = HTTPServer(("127.0.0.1", 0), handler_class)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


@pytest.fixture
def backend():
    class Backend(BaseHTTPRequestHandler):
        answer, seen = (200, {"status": "queued", "job_id": "fc-1"}), []

        def _answer(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            Backend.seen.append((self.path, json.loads(body) if body else None))
            self.send_response(Backend.answer[0])
            self.end_headers()
            self.wfile.write(json.dumps(Backend.answer[1]).encode())

        do_GET = do_POST = _answer

        def log_message(self, *args):
            pass

    server = serve(Backend)
    Backend.address = f"http://127.0.0.1:{server.server_port}/"
    yield Backend
    server.shutdown()


@pytest.fixture
def call(backend, monkeypatch):
    monkeypatch.setenv("MODAL_WEBHOOK_URL", backend.address)
    monkeypatch.setenv("MODAL_STATUS_URL", backend.address + "status")
    monkeypatch.setattr(handler, "log_message", lambda *args: None)
    server = serve(handler)

    def send(method, path="/api", body=None):
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
        connection.request(method, path, body if body is None or isinstance(body, str) else json.dumps(body))
        response = connection.getresponse()
        return response.status, json.loads(response.read())

    yield send
    server.shutdown()


def test_starts_a_job_and_passes_on_only_known_fields(call, backend):
    status, body = call("POST", body={"url": "u", "access_token": "t", "accept_terms": True, "user_email": "x"})
    assert (status, body["job_id"]) == (202, "fc-1")
    assert backend.seen[-1][1] == {"url": "u", "access_token": "t", "drive_folder_id": None, "accept_terms": True}


def test_reports_the_job(call, backend):
    backend.answer = (200, {"status": "running"})
    assert call("GET", "/api?job_id=fc-1%26x") == (200, {"status": "running"})
    assert backend.seen[-1][0] == "/status?job_id=fc-1%26x"


def test_passes_on_why_a_request_was_refused(call, backend):
    backend.answer = (401, {"detail": "Sign in again."})
    assert call("POST", body={"url": "u"}) == (401, {"error": "Sign in again."})


def test_hides_backend_failures(call, backend):
    backend.answer = (500, {"detail": "secret trace"})
    status, body = call("POST", body={"url": "u"})
    assert status == 502 and "secret" not in body["error"]


@pytest.mark.parametrize("body", ["", "{", "[]", '"x"', "x" * (MAX_BODY_BYTES + 1)])
def test_refuses_bad_bodies(call, body):
    assert call("POST", body=body)[0] == 400


def test_says_so_when_not_set_up(call, monkeypatch):
    monkeypatch.delenv("MODAL_WEBHOOK_URL")
    assert call("POST", body={"url": "u"})[0] == 503


def test_finds_the_status_address(monkeypatch):
    monkeypatch.delenv("MODAL_STATUS_URL", raising=False)
    assert status_address("https://me--app-webhook.modal.run") == "https://me--app-status.modal.run"
