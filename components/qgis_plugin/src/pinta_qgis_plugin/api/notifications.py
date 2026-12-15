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

import functools
import json
import logging
from urllib.parse import quote

from qgis.core import QgsNetworkAccessManager
from qgis.PyQt.QtCore import QObject, QTimer, QUrl, pyqtSignal
from qgis.PyQt.QtNetwork import QNetworkReply, QNetworkRequest

from pinta_qgis_plugin.api import api_client

LOGGER = logging.getLogger(__name__)

RECONNECT_DELAY_MS = 5000
TRANSFER_TIMEOUT_MS = 60000


class WorkflowEventListener(QObject):
    """Listens to the backend's server-sent events for this plugin session."""

    workflow_event = pyqtSignal(dict)

    def __init__(self, base_url: str, client_id: str) -> None:
        super().__init__()
        self._url = f"{base_url.rstrip('/')}/events?client_id={quote(client_id)}"
        self._reply: QNetworkReply | None = None
        self._buffer = ""
        self._stopped = False
        self._reconnect_timer = QTimer(self)
        self._reconnect_timer.setSingleShot(True)
        self._reconnect_timer.timeout.connect(self.ensure_connected)

    def ensure_connected(self) -> None:
        """Open the event stream unless it is already open."""
        self._stopped = False
        if self._reply is not None:
            return
        request = QNetworkRequest(QUrl(self._url))
        request.setRawHeader(b"Accept", b"text/event-stream")
        request.setTransferTimeout(TRANSFER_TIMEOUT_MS)
        self._buffer = ""
        reply = QgsNetworkAccessManager.instance().get(request)
        reply.readyRead.connect(self._read)
        reply.finished.connect(self._reconnect)
        self._reply = reply

    def stop(self) -> None:
        """Close the event stream and stop reconnecting."""
        self._stopped = True
        self._reconnect_timer.stop()
        if self._reply is not None:
            reply, self._reply = self._reply, None
            reply.abort()
            reply.deleteLater()

    def _read(self) -> None:
        if self._reply is None:
            return
        self._buffer += bytes(self._reply.readAll()).decode("utf-8", "replace")
        *frames, self._buffer = self._buffer.replace("\r\n", "\n").split("\n\n")
        for frame in frames:
            self._emit_frame(frame)

    def _emit_frame(self, frame: str) -> None:
        data = "\n".join(
            line.removeprefix("data:").strip()
            for line in frame.splitlines()
            if line.startswith("data:")
        )
        if not data:
            return
        try:
            self.workflow_event.emit(json.loads(data))
        except json.JSONDecodeError:
            LOGGER.warning("Ignoring malformed workflow event: %s", data)

    def _reconnect(self) -> None:
        if self._reply is not None:
            self._reply.deleteLater()
            self._reply = None
        if not self._stopped:
            self._reconnect_timer.start(RECONNECT_DELAY_MS)


@functools.lru_cache(maxsize=1)
def get_event_listener() -> WorkflowEventListener:
    """Returns the WorkflowEventListener of this plugin session."""
    client = api_client.get_api_client()
    return WorkflowEventListener(client.base_url, client.client_id)
