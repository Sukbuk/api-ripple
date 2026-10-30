from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from apiripple.notify.hub import emit_notification_event
from apiripple.notify.webhook import standard_webhooks_signature
from apiripple.store.db import Store


class _Handler(BaseHTTPRequestHandler):
    last_body: bytes = b""
    last_headers: dict[str, str] = {}

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        _Handler.last_body = body
        _Handler.last_headers = {k: v for k, v in self.headers.items()}
        self.send_response(200)
        self.end_headers()

    def log_message(self, format: str, *args: object) -> None:
        return


def test_webhook_signature_and_delivery(tmp_path) -> None:
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    store = Store(tmp_path / "state.db")
    store.init_schema()
    secret = "whsec_test_secret_12345678"
    url = f"http://127.0.0.1:{port}/hook"
    rule_id = store.create_notification_rule(
        "test.ping",
        "webhook",
        {"url": url, "secret": secret},
    )
    assert rule_id > 0

    event_id = emit_notification_event(store, "test.ping", {"hello": "world"})
    assert event_id

    msg_id = _Handler.last_headers.get("Webhook-Id") or _Handler.last_headers.get("webhook-id")
    ts = _Handler.last_headers.get("Webhook-Timestamp") or _Handler.last_headers.get(
        "webhook-timestamp"
    )
    sig_header = _Handler.last_headers.get("Webhook-Signature") or _Handler.last_headers.get(
        "webhook-signature"
    )
    assert msg_id and ts and sig_header
    expected = standard_webhooks_signature(secret, msg_id, ts, _Handler.last_body)
    assert sig_header.endswith(expected)

    payload = json.loads(_Handler.last_body.decode("utf-8"))
    assert payload["type"] == "test.ping"
    server.shutdown()


def test_breaking_change_deduped_once(tmp_path) -> None:
    store = Store(tmp_path / "state.db")
    store.init_schema()
    store.create_notification_rule("changes.breaking", "inapp", {})
    from apiripple.notify.hub import maybe_notify_breaking_change

    detail = {"severity": "breaking", "message": "removed field", "path": "response.200.id"}
    maybe_notify_breaking_change(store, page_key="k1", run_id=1, detail=detail)
    maybe_notify_breaking_change(store, page_key="k1", run_id=1, detail=detail)
    events = store.list_notify_events(limit=10)
    assert len(events) == 1
