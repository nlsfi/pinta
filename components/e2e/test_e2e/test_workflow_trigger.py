# Copyright (c) 2026 National Land Survey of Finland
# (https://www.maanmittauslaitos.fi/en).
# This file is part of the Pinta.
# Licensed under the MIT License; see the repository LICENSE file.

import json

import pytest
import requests
from pinta_common import constants
from pinta_e2e_utils.airflow_client import AirflowClient, DagRun

HELLO_WORLD_TAG = constants.DAG_ID_HELLO_WORLD
DAG_RUN_TIMEOUT_S = 300.0
CLIENT_ID = "e2e-workflow-events"


@pytest.mark.xdist_group("airflow")
def test_print_hello_world_runs_to_success(
    backend_url: str,
    airflow_client: AirflowClient,
) -> None:
    response = requests.post(
        f"{backend_url}/workflows/{HELLO_WORLD_TAG}",
        json={"parameters": {"name": "Pinta"}},
        headers={"Accept-Language": "en", "X-Pinta-Client-Id": CLIENT_ID},
        timeout=30,
    )
    assert response.status_code == 202, response.text
    dag = DagRun.from_api(response.json())
    assert dag.id == HELLO_WORLD_TAG
    assert dag.run_id.startswith("manual__")

    state = airflow_client.wait_for_dag_run(dag, timeout=DAG_RUN_TIMEOUT_S)
    assert state == "success", (
        f"DAG run finished with state={state}\n"
        f"{airflow_client.describe_failed_run(dag)}"
    )

    with requests.get(
        f"{backend_url}/events",
        params={"client_id": CLIENT_ID},
        stream=True,
        timeout=60,
    ) as events:
        data = next(
            line
            for line in events.iter_lines(decode_unicode=True)
            if line.startswith("data: ")
        )
    event = json.loads(data.removeprefix("data: "))
    assert event["dag_run_id"] == dag.run_id
    assert event["state"] == "success"
    assert event["error"] is None


def test_workflow_endpoint_rejects_invalid_parameters(backend_url: str) -> None:
    response = requests.post(
        f"{backend_url}/workflows/{HELLO_WORLD_TAG}",
        json={"parameters": {"name": 42}},
        headers={"Accept-Language": "en"},
        timeout=30,
    )
    assert response.status_code == 400, response.text
    detail = response.json()["detail"]
    assert detail.startswith("Invalid workflow parameters:")
    assert "name" in detail
