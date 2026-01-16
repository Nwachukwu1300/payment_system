"""
Configuration management for the payment authorization simulator.

Uses pydantic-settings for type-safe configuration from environment variables.
Supports different environments (dev, staging, prod).
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, PostgresDsn
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Environment
    environment: Literal["development", "staging", "production"] = Field(
        default="development",
        description="Runtime environment",
    )

    # API Settings
    api_host: str = Field(default="0.0.0.0", description="API host address")
    api_port: int = Field(default=8000, description="API port")
    debug: bool = Field(default=True, description="Enable debug mode")

    # Database Settings
    database_url: PostgresDsn = Field(
        default="postgresql+asyncpg://postgres:postgres@db:5432/payment_sim",
        description="PostgreSQL connection URL",
    )
    db_pool_size: int = Field(default=20, description="Database connection pool size")
    db_max_overflow: int = Field(
        default=10, description="Max connections beyond pool size"
    )

    # Logging
    log_level: str = Field(default="INFO", description="Logging level")
    log_json: bool = Field(
        default=True, description="Use JSON structured logging"
    )

    # Simulation Parameters (placeholder for future stages)
    simulation_default_timeout_ms: int = Field(
        default=5000,
        description="Default timeout for simulated operations in milliseconds",
    )

    @property
    def is_development(self) -> bool:
        """Check if running in development mode."""
        return self.environment == "development"

    @property
    def is_production(self) -> bool:
        """Check if running in production mode."""
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    """
    Get cached settings instance.

    Using lru_cache ensures we only load settings once during the application lifecycle.
    """
    return Settings()
