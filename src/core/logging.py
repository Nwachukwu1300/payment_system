"""
Structured logging configuration for the payment authorization simulator.

Provides JSON-formatted logs with request IDs and transaction context.
This is critical for tracing payment flows through the system.
"""

import logging
import sys
from contextvars import ContextVar
from typing import Any, Dict, Optional

from pythonjsonlogger import jsonlogger

from src.core.config import get_settings

# Context variables for request and transaction tracking
request_id_var: ContextVar[Optional[str]] = ContextVar("request_id", default=None)
transaction_id_var: ContextVar[Optional[str]] = ContextVar(
    "transaction_id", default=None
)


class ContextJsonFormatter(jsonlogger.JsonFormatter):
    """
    Custom JSON formatter that includes context variables.

    Automatically adds request_id and transaction_id to all log records
    when they are set in the context.
    """

    def add_fields(
        self,
        log_record: Dict[str, Any],
        record: logging.LogRecord,
        message_dict: Dict[str, Any],
    ) -> None:
        """Add custom fields to the log record."""
        super().add_fields(log_record, record, message_dict)

        # Add timestamp
        log_record["timestamp"] = self.formatTime(record, self.datefmt)

        # Add context IDs if available
        request_id = request_id_var.get()
        if request_id:
            log_record["request_id"] = request_id

        transaction_id = transaction_id_var.get()
        if transaction_id:
            log_record["transaction_id"] = transaction_id

        # Add service name
        log_record["service"] = "payment-authorization-simulator"


def setup_logging() -> None:
    """
    Configure structured logging for the application.

    In production, logs are JSON-formatted for ingestion by log aggregators.
    In development, can optionally use plain text for readability.
    """
    settings = get_settings()

    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(settings.log_level)

    # Remove existing handlers
    root_logger.handlers.clear()

    # Create console handler
    console_handler = logging.StreamHandler(sys.stdout)

    if settings.log_json:
        # JSON formatter for production
        formatter = ContextJsonFormatter(
            "%(timestamp)s %(name)s %(levelname)s %(message)s"
        )
    else:
        # Simple formatter for development
        formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        )

    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    # Set specific log levels for noisy libraries
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger instance for a specific module.

    Args:
        name: Logger name, typically __name__ of the calling module

    Returns:
        Configured logger instance
    """
    return logging.getLogger(name)


def set_request_id(request_id: str) -> None:
    """Set the request ID in the current context."""
    request_id_var.set(request_id)


def set_transaction_id(transaction_id: str) -> None:
    """Set the transaction ID in the current context."""
    transaction_id_var.set(transaction_id)


def clear_context() -> None:
    """Clear all context variables."""
    request_id_var.set(None)
    transaction_id_var.set(None)
