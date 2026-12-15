# Copyright (C) 2026 Pinta QGIS Plugin Contributors.
#
#
# This file is part of Pinta QGIS Plugin.
#
# Pinta QGIS Plugin is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 2 of the License, or
# (at your option) any later version.
#
# Pinta QGIS Plugin is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with Pinta QGIS Plugin.  If not, see <https://www.gnu.org/licenses/>.

import http.server
import json
import threading
from collections.abc import Iterator
from typing import Any

import pytest
from pytestqt.qtbot import QtBot

from pinta_qgis_plugin.api import notifications

EVENT = {"dag_id": "dag", "dag_run_id": "run1", "state": "success", "error": None}


class _EventStreamHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.server.requested_path = self.path  # type: ignore[attr-defined]
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        payload = f"data: {json.dumps(EVENT)}\n\n"
        self.wfile.write(b": keepalive\n\n")
        self.wfile.write(payload[:10].encode())
        self.wfile.flush()
        self.wfile.write(payload[10:].encode())
        self.wfile.flush()
        self.server.done.wait(5)  # type: ignore[attr-defined]

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        pass


@pytest.fixture
def event_server() -> Iterator[http.server.ThreadingHTTPServer]:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _EventStreamHandler)
    server.done = threading.Event()  # type: ignore[attr-defined]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server
    server.done.set()  # type: ignore[attr-defined]
    server.shutdown()
    server.server_close()


def test_listener_emits_workflow_event_from_chunked_stream(
    qtbot: QtBot, event_server: http.server.ThreadingHTTPServer
) -> None:
    port = event_server.server_address[1]
    listener = notifications.WorkflowEventListener(f"http://127.0.0.1:{port}/", "a b")

    with qtbot.waitSignal(listener.workflow_event, timeout=5000) as blocker:
        listener.ensure_connected()
    listener.stop()

    assert blocker.args == [EVENT]
    assert event_server.requested_path == "/events?client_id=a%20b"  # type: ignore[attr-defined]
