# Copyright (c) 2026 National Land Survey of Finland
# (https://www.maanmittauslaitos.fi/en).
# This file is part of the Pinta.
# Licensed under the MIT License; see the repository LICENSE file.

import json

import httpx
from pinta_common import constants

from pinta_backend_test_utils import (
    STUB_AIRFLOW_PASSWORD,
    STUB_AIRFLOW_USERNAME,
    StubAirflowState,
)

DAG_TAG = constants.DAG_ID_HELLO_WORLD


def test_integration_trigger_workflow_against_stub_airflow(
    backend_with_stub_airflow: str,
    stub_airflow: tuple[str, StubAirflowState],
) -> None:
    _, state = stub_airflow
    state["token_requests"].clear()
    state["trigger_requests"].clear()

    response = httpx.post(
        f"{backend_with_stub_airflow}/workflows/{DAG_TAG}",
        json={"parameters": {"name": "Pinta"}},
        timeout=10,
    )

    assert response.status_code == 202, response.text
    body = response.json()
    assert body["dag_id"] == DAG_TAG
    assert body["dag_run_id"].startswith("manual__")
    assert body["message"]

    assert state["token_requests"] == [
        {"username": STUB_AIRFLOW_USERNAME, "password": STUB_AIRFLOW_PASSWORD}
    ]
    assert len(state["trigger_requests"]) == 1
    triggered = state["trigger_requests"][0]
    assert triggered["dag_id"] == DAG_TAG
    assert triggered["payload"]["conf"] == {"name": "Pinta"}


def test_integration_rejects_wrong_param_type_before_trigger(
    backend_with_stub_airflow: str,
    stub_airflow: tuple[str, StubAirflowState],
) -> None:
    _, state = stub_airflow
    state["trigger_requests"].clear()

    response = httpx.post(
        f"{backend_with_stub_airflow}/workflows/{DAG_TAG}",
        json={"parameters": {"name": 42}},
        timeout=10,
    )

    assert response.status_code == 400, response.text
    assert "name" in response.json()["detail"]
    # Validation runs before any trigger — Airflow should not see this request.
    assert state["trigger_requests"] == []


def test_integration_finished_run_is_streamed_to_triggering_client(
    backend_with_stub_airflow: str,
) -> None:
    response = httpx.post(
        f"{backend_with_stub_airflow}/workflows/{DAG_TAG}",
        headers={"X-Pinta-Client-Id": "client-1"},
        timeout=10,
    )
    dag_run_id = response.json()["dag_run_id"]

    with httpx.stream(
        "GET",
        f"{backend_with_stub_airflow}/events",
        params={"client_id": "client-1"},
        timeout=10,
    ) as events:
        data = next(line for line in events.iter_lines() if line.startswith("data: "))

    event = json.loads(data.removeprefix("data: "))
    assert event["dag_run_id"] == dag_run_id
    assert event["state"] == "success"
