"""Shared FastAPI dependency providers."""

from __future__ import annotations

from collections.abc import Generator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session, sessionmaker

from orbito.shared.secrets import SecretStoreProtocol


def get_session(request: Request) -> Generator[Session, None, None]:
    """Provide a request-scoped SQLAlchemy session from app state."""
    session_factory: sessionmaker[Session] = request.app.state.session_factory
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


def get_secret_store(request: Request) -> SecretStoreProtocol:
    """Provide the configured OS/in-memory secret store from app state (ADR-0005)."""
    store: SecretStoreProtocol = request.app.state.secret_store
    return store


DbSession = Annotated[Session, Depends(get_session)]
SecretStoreDep = Annotated[SecretStoreProtocol, Depends(get_secret_store)]
