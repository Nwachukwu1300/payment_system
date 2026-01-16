"""
Shared API dependencies.

This module contains FastAPI dependencies that can be used across multiple endpoints.
Currently minimal, but will grow as we add authorization logic, rate limiting, etc.
"""

from typing import AsyncGenerator

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from db.session import get_db


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependency for getting database sessions.

    This is a convenience wrapper around db.session.get_db.

    Example:
        @router.get("/transactions")
        async def get_transactions(db: AsyncSession = Depends(get_db_session)):
            # Use db session
            pass
    """
    async for session in get_db():
        yield session
