"""
Main FastAPI application entry point.

This is the core of the payment authorization simulator API.
Handles startup/shutdown, middleware, and route registration.
"""

import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from api.analytics import router as analytics_router
from api.health import router as health_router
from db.session import close_db, init_db
from src.core.config import get_settings
from src.core.logging import (
    clear_context,
    get_logger,
    set_request_id,
    setup_logging,
)

# Initialize logging first
setup_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan manager.

    Handles startup and shutdown events.
    """
    # Startup
    logger.info("Starting payment authorization simulator")
    settings = get_settings()
    logger.info(
        f"Environment: {settings.environment}, Debug: {settings.debug}"
    )

    # Initialize database
    await init_db()

    yield

    # Shutdown
    logger.info("Shutting down payment authorization simulator")
    await close_db()


# Create FastAPI application
app = FastAPI(
    title="Payment Authorization Simulator",
    description=(
        "A platform for simulating card payment authorization flows including "
        "merchant requests, gateway processing, acquirer routing, network routing, "
        "and issuer authorization decisions."
    ),
    version="0.1.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def add_request_id_middleware(request: Request, call_next):
    """
    Middleware to add request ID to all requests.

    Generates a unique request ID for tracing requests through the system.
    The request ID is added to the response headers and logging context.
    """
    # Generate or extract request ID
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))

    # Set in logging context
    set_request_id(request_id)

    try:
        # Process request
        response = await call_next(request)

        # Add request ID to response headers
        response.headers["X-Request-ID"] = request_id

        return response
    finally:
        # Clear context after request
        clear_context()


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """
    Global exception handler.

    Catches unhandled exceptions and returns structured error responses.
    """
    logger.error(
        f"Unhandled exception: {exc}",
        exc_info=True,
        extra={"path": request.url.path, "method": request.method},
    )

    return JSONResponse(
        status_code=500,
        content={
            "error": "internal_server_error",
            "message": "An unexpected error occurred",
        },
    )


# Register routers
app.include_router(health_router, tags=["Health"])
app.include_router(analytics_router, tags=["Analytics"])


if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "src.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.debug,
    )
