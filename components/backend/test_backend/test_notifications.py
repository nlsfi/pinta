# Copyright (c) 2026 National Land Survey of Finland
# (https://www.maanmittauslaitos.fi/en).
# This file is part of the Pinta.
# Licensed under the MIT License; see the repository LICENSE file.

import json
from typing import Any
from unittest import mock

import pytest
from airflow_client.client.models.dag_run_state import DagRunState
from pytest_mock import MockerFixture

from pinta_backend import airflow_client, exceptions, models, notifications


@pytest.fixture
def mock_client() -> mock.AsyncMock:
    return mock.AsyncMock(spec=airflow_client.AirflowClient)


@pytest.fixture
def notifier() -> notifications.WorkflowNotifier:
    return notifications.WorkflowNotifier(poll_interval_seconds=0)


def _track(
    notifier: notifications.WorkflowNotifier,
    client: mock.AsyncMock,
    client_id: str = "c1",
) -> None:
    notifier.track_run(client_id, client, "dag", "run1")


async def _next_event(notifier: notifications.WorkflowNotifier) -> dict[str, Any]:
    frame = await anext(notifier.subscribe("c1"))
    assert frame.startswith("data: ")
    return json.loads(frame.removeprefix("data: "))


async def _wait_for_pollers(notifier: notifications.WorkflowNotifier) -> None:
    for task in list(notifier._tasks):
        await task


@pytest.mark.anyio
async def test_poll_sends_success_event_to_connected_client(
    notifier: notifications.WorkflowNotifier,
    mock_client: mock.AsyncMock,
) -> None:
    mock_client.get_dag_run_state.side_effect = [
        DagRunState.RUNNING,
        DagRunState.SUCCESS,
    ]

    _track(notifier, mock_client)
    await _wait_for_pollers(notifier)

    event = await _next_event(notifier)
    assert event["state"] == "success"
    assert event["dag_run_id"] == "run1"
    assert event["error"] is None


@pytest.mark.anyio
async def test_poll_includes_error_when_run_failed(
    notifier: notifications.WorkflowNotifier,
    mock_client: mock.AsyncMock,
) -> None:
    mock_client.get_dag_run_state.return_value = DagRunState.FAILED
    mock_client.get_failure_error.return_value = models.WorkflowError(
        summary="ValueError: boom", details="details"
    )

    _track(notifier, mock_client)
    await _wait_for_pollers(notifier)

    event = await _next_event(notifier)
    assert event["state"] == "failed"
    assert event["error"] == {"summary": "ValueError: boom", "details": "details"}


@pytest.mark.anyio
async def test_poll_sends_event_without_error_when_failure_lookup_fails(
    notifier: notifications.WorkflowNotifier,
    mock_client: mock.AsyncMock,
) -> None:
    mock_client.get_dag_run_state.return_value = DagRunState.FAILED
    mock_client.get_failure_error.side_effect = exceptions.AirflowUnreachableError("x")

    _track(notifier, mock_client)
    await _wait_for_pollers(notifier)

    event = await _next_event(notifier)
    assert event["state"] == "failed"
    assert event["error"] is None


@pytest.mark.anyio
async def test_poll_gives_up_after_repeated_airflow_errors(
    notifier: notifications.WorkflowNotifier,
    mock_client: mock.AsyncMock,
) -> None:
    mock_client.get_dag_run_state.side_effect = exceptions.AirflowUnreachableError("x")

    _track(notifier, mock_client)
    await _wait_for_pollers(notifier)

    assert (
        mock_client.get_dag_run_state.await_count
        == notifications.MAX_CONSECUTIVE_POLL_FAILURES
    )


@pytest.mark.anyio
async def test_subscribe_yields_keepalive_when_no_events(
    notifier: notifications.WorkflowNotifier,
    mocker: MockerFixture,
) -> None:
    mocker.patch.object(notifications, "KEEPALIVE_SECONDS", 0.01)

    assert await anext(notifier.subscribe("c1")) == ": keepalive\n\n"


@pytest.mark.anyio
async def test_subscribe_delivers_event_finished_before_subscribing(
    notifier: notifications.WorkflowNotifier,
    mock_client: mock.AsyncMock,
) -> None:
    mock_client.get_dag_run_state.return_value = DagRunState.SUCCESS
    _track(notifier, mock_client)
    await _wait_for_pollers(notifier)

    assert (await _next_event(notifier))["state"] == "success"
