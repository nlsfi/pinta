# Copyright (c) 2026 National Land Survey of Finland
# (https://www.maanmittauslaitos.fi/en).
# This file is part of the Pinta.
# Licensed under the MIT License; see the repository LICENSE file.

import asyncio
import functools
import logging
from collections.abc import AsyncGenerator

from pinta_backend import airflow_client, exceptions, models, settings

LOGGER = logging.getLogger(__name__)

MAX_CONSECUTIVE_POLL_FAILURES = 10
MAX_PENDING_EVENTS_PER_CLIENT = 20
KEEPALIVE_SECONDS = 15
TERMINAL_STATES = {"success", "failed"}


class WorkflowNotifier:
    """Poll Airflow for tracked runs and queue finished events per client."""

    def __init__(self, poll_interval_seconds: float) -> None:
        self._poll_interval_seconds = poll_interval_seconds
        self._queues: dict[str, asyncio.Queue[models.WorkflowEvent]] = {}
        self._tasks: set[asyncio.Task[None]] = set()

    async def subscribe(self, client_id: str) -> AsyncGenerator[str, None]:
        """Yield server-sent events for the client, with periodic keep-alives."""
        queue = self._queue(client_id)
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), KEEPALIVE_SECONDS)
            except TimeoutError:
                yield ": keepalive\n\n"
            else:
                yield f"data: {event.model_dump_json()}\n\n"

    def track_run(
        self,
        client_id: str,
        client: airflow_client.AirflowClient,
        dag_id: str,
        dag_run_id: str,
    ) -> None:
        """Start polling the run and notify ``client_id`` when it finishes."""
        task = asyncio.create_task(self._poll(client_id, client, dag_id, dag_run_id))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def shutdown(self) -> None:
        """Cancel all running pollers."""
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    def _queue(self, client_id: str) -> asyncio.Queue[models.WorkflowEvent]:
        return self._queues.setdefault(
            client_id, asyncio.Queue(maxsize=MAX_PENDING_EVENTS_PER_CLIENT)
        )

    async def _poll(
        self,
        client_id: str,
        client: airflow_client.AirflowClient,
        dag_id: str,
        dag_run_id: str,
    ) -> None:
        failures = 0
        while True:
            try:
                state = (await client.get_dag_run_state(dag_id, dag_run_id)).value
            except exceptions.AirflowClientError:
                failures += 1
                if failures >= MAX_CONSECUTIVE_POLL_FAILURES:
                    LOGGER.exception(
                        "Giving up tracking run %s of %s", dag_run_id, dag_id
                    )
                    return
            else:
                failures = 0
                if state in TERMINAL_STATES:
                    await self._publish(client_id, client, dag_id, dag_run_id, state)
                    return
            await asyncio.sleep(self._poll_interval_seconds)

    async def _publish(
        self,
        client_id: str,
        client: airflow_client.AirflowClient,
        dag_id: str,
        dag_run_id: str,
        state: str,
    ) -> None:
        error = None
        if state == "failed":
            try:
                error = await client.get_failure_error(dag_id, dag_run_id)
            except exceptions.AirflowClientError:
                LOGGER.exception("Could not read failure of run %s", dag_run_id)
        event = models.WorkflowEvent(
            dag_id=dag_id,
            dag_run_id=dag_run_id,
            state=state,  # type: ignore[arg-type]
            error=error,
        )
        try:
            self._queue(client_id).put_nowait(event)
        except asyncio.QueueFull:
            LOGGER.warning("Dropping event for client %s: queue is full", client_id)


@functools.lru_cache(maxsize=1)
def get_notifier() -> WorkflowNotifier:
    """Return the process-wide WorkflowNotifier."""
    return WorkflowNotifier(settings.get_settings().workflow_poll_interval_seconds)
