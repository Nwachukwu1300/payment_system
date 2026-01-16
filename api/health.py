"""
Health check endpoints.

Provides basic health checks and database connectivity verification.
These endpoints are used by load balancers and monitoring systems.
"""

from fastapi import APIRouter, status
from pydantic import BaseModel

from db.session import check_db_health
from src.core.logging import get_logger

logger = get_logger(__name__)

router = APIRouter()


class HealthResponse(BaseModel):
    """Health check response model."""

    status: str
    service: str
    version: str


class DatabaseHealthResponse(BaseModel):
    """Database health check response model."""

    status: str
    database: str
    connected: bool


@router.get(
    "/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Basic health check",
    description="Returns the health status of the service.",
)
async def health_check() -> HealthResponse:
    """
    Basic health check endpoint.

    Returns:
        HealthResponse: Service health status
    """
    return HealthResponse(
        status="healthy",
        service="payment-authorization-simulator",
        version="0.1.0",
    )


@router.get(
    "/health/db",
    response_model=DatabaseHealthResponse,
    summary="Database health check",
    description="Verifies database connectivity.",
)
async def database_health_check() -> DatabaseHealthResponse:
    """
    Database health check endpoint.

    Verifies that the database is accessible and responding to queries.

    Returns:
        DatabaseHealthResponse: Database health status
    """
    is_healthy = await check_db_health()

    if not is_healthy:
        logger.warning("Database health check failed")

    return DatabaseHealthResponse(
        status="healthy" if is_healthy else "unhealthy",
        database="postgresql",
        connected=is_healthy,
    )
