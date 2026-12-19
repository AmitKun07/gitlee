from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class DependencyCheckSchema(BaseModel):
    """Validated dependency status returned by the FastAPI backend."""

    status: Literal["up", "down"]
    detail: str | None = None


class BackendHealthResponse(BaseModel):
    """Validated response payload from GET /api/v1/health."""

    status: Literal["healthy", "degraded"]
    service: str
    version: str
    environment: str
    checks: dict[str, DependencyCheckSchema] = Field(default_factory=dict)
    timestamp: datetime


class HealthToolOutput(BaseModel):
    """Structured MCP tool output returned by gitlee_health."""

    reachable: bool
    backend_url: str
    health: BackendHealthResponse | None = None
    error: str | None = None
