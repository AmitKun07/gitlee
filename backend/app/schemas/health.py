from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class DependencyStatus(BaseModel):
    """Health status for an individual infrastructure dependency."""

    status: Literal["up", "down"]
    detail: str | None = None


class LiveHealthResponse(BaseModel):
    """Response model for the liveness probe endpoint."""

    status: Literal["live"] = "live"
    service: str
    version: str
    timestamp: datetime


class ReadyHealthResponse(BaseModel):
    """Response model for the readiness probe endpoint."""

    status: Literal["ready", "not_ready"]
    service: str
    version: str
    checks: dict[str, DependencyStatus] = Field(default_factory=dict)
    timestamp: datetime


class ApiHealthResponse(BaseModel):
    """Response model for the /api/v1/health endpoint."""

    status: Literal["healthy", "degraded"]
    service: str
    version: str
    environment: str
    checks: dict[str, DependencyStatus] = Field(default_factory=dict)
    timestamp: datetime
