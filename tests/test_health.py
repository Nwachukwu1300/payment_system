"""
Health check endpoint tests.

Tests basic health check and database connectivity verification.
"""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_health_check(client: AsyncClient):
    """
    Test the basic health check endpoint.

    Verifies that the service is running and returns the correct response.
    """
    response = await client.get("/health")

    assert response.status_code == 200

    data = response.json()
    assert data["status"] == "healthy"
    assert data["service"] == "payment-authorization-simulator"
    assert data["version"] == "0.1.0"


@pytest.mark.asyncio
async def test_database_health_check(client: AsyncClient):
    """
    Test the database health check endpoint.

    Verifies that the database is accessible and responding.
    """
    response = await client.get("/health/db")

    assert response.status_code == 200

    data = response.json()
    assert data["status"] == "healthy"
    assert data["database"] == "postgresql"
    assert data["connected"] is True


@pytest.mark.asyncio
async def test_request_id_header(client: AsyncClient):
    """
    Test that request ID is added to response headers.

    Verifies the request ID middleware is working correctly.
    """
    # Send request without request ID
    response = await client.get("/health")
    assert "x-request-id" in response.headers

    # Send request with custom request ID
    custom_request_id = "test-request-123"
    response = await client.get(
        "/health", headers={"X-Request-ID": custom_request_id}
    )
    assert response.headers["x-request-id"] == custom_request_id
