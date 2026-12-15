# Copyright (c) 2026 National Land Survey of Finland
# (https://www.maanmittauslaitos.fi/en).
# This file is part of the Pinta.
# Licensed under the MIT License; see the repository LICENSE file.

from enum import StrEnum
from typing import Any, Literal

import pydantic


class HealthStatus(StrEnum):
    """Service health status."""

    UP = "UP"
    DOWN = "DOWN"


class ApiDependencyHealth(pydantic.BaseModel):
    """Health response for a dependency."""

    status: HealthStatus
    detail: str | None = None


class ApiHealth(pydantic.BaseModel):
    """Api health response."""

    versions: dict[str, Any]
    airflow: ApiDependencyHealth
    primary_db: ApiDependencyHealth
    parsed_language: str

    @pydantic.computed_field  # type: ignore[prop-decorator]
    @property
    def status(self) -> HealthStatus:
        """Derive overall status from all dependency healths."""
        dependencies = (self.airflow, self.primary_db)
        return (
            HealthStatus.UP
            if all(d.status == HealthStatus.UP for d in dependencies)
            else HealthStatus.DOWN
        )


class WorkflowTriggerRequest(pydantic.BaseModel):
    """Optional payload forwarded to the Airflow DAG run as ``conf``."""

    model_config = pydantic.ConfigDict(extra="forbid")

    parameters: dict[str, Any] | None = None
    production_area_id: str | None = None


class WorkflowRunStarted(pydantic.BaseModel):
    """Response payload returned after a workflow run is triggered."""

    message: str
    dag_id: str
    dag_run_id: str


class WorkflowError(pydantic.BaseModel):
    """Failure reason of a workflow run."""

    summary: str
    details: str


class WorkflowEvent(pydantic.BaseModel):
    """Server-sent event sent to the client that started a finished workflow run."""

    type: Literal["workflow_finished"] = "workflow_finished"
    dag_id: str
    dag_run_id: str
    state: Literal["success", "failed"]
    error: WorkflowError | None = None


class JobDatabaseDeleted(pydantic.BaseModel):
    """Response payload returned after a job database is deleted."""

    message: str
    production_area_id: str
    database_name: str | None = None


class ErrorResponse(pydantic.BaseModel):
    """Translated error payload."""

    message: str
