"""Vercel function that passes requests from the page to the Modal backend.

POST /api            starts a job
GET  /api?job_id=ID  returns the job's state
GET  /api            health check
"""

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler

MAX_BODY_BYTES = 16_384
FIELDS = ("url", "access_token", "drive_folder_id", "accept_terms")


def status_address(webhook: str) -> str:
    """Modal names both endpoints after their functions: ...-webhook.modal.run and ...-status.modal.run."""
    return os.environ.get("MODAL_STATUS_URL") or webhook.replace("-webhook.", "-status.", 1)


class handler(BaseHTTPRequestHandler):
    def _reply(self, code: int, body: dict) -> None:
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _forward(self, request, success: int) -> None:
        """Relays the backend's answer, including its reason for refusing a request."""
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                self._reply(success, json.loads(response.read()))
        except urllib.error.HTTPError as error:
            try:
                message = json.loads(error.read())["detail"]
            except (ValueError, KeyError, TypeError):
                message = None
            if isinstance(message, str) and 400 <= error.code < 500:
                self._reply(error.code, {"error": message})
            else:
                self._reply(502, {"error": "The backend had a problem. Try again."})
        except (OSError, ValueError):
            self._reply(502, {"error": "The backend did not answer. Try again."})

    def _webhook(self):
        address = os.environ.get("MODAL_WEBHOOK_URL")
        if not address:
            self._reply(503, {"error": "The backend is not set up. Set MODAL_WEBHOOK_URL in Vercel."})
        return address

    def do_GET(self):
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        job_id = query.get("job_id", [""])[0]
        if not job_id:
            return self._reply(200, {"status": "ok"})
        webhook = self._webhook()
        if webhook:
            self._forward(status_address(webhook) + "?" + urllib.parse.urlencode({"job_id": job_id}), 200)

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= MAX_BODY_BYTES:
                return self._reply(400, {"error": "Send a small JSON body."})
            data = json.loads(self.rfile.read(length))
        except ValueError:
            return self._reply(400, {"error": "The body is not valid JSON."})
        if not isinstance(data, dict):
            return self._reply(400, {"error": "The body must be a JSON object."})
        webhook = self._webhook()
        if webhook:
            payload = json.dumps({field: data.get(field) for field in FIELDS}).encode()
            self._forward(
                urllib.request.Request(webhook, data=payload, headers={"Content-Type": "application/json"}), 202
            )
