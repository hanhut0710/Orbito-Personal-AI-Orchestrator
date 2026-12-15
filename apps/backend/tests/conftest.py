"""Shared pytest fixtures for backend API integration tests."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from orbito.main import create_app
from orbito.shared.config import Settings
from orbito.shared.secrets import InMemorySecretStore

BACKEND_ROOT = Path(__file__).resolve().parents[1]
TEST_TOKEN = "test-session-token-for-pytest"
AUTH_HEADERS = {"Authorization": f"Bearer {TEST_TOKEN}"}


@pytest.fixture()
def api_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[TestClient, None, None]:
    """Provide an authenticated FastAPI TestClient backed by a freshly migrated orbito.db."""
    monkeypatch.setenv("ORBITO_DATA_DIR", str(tmp_path))
    db_path = tmp_path / "orbito.db"

    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path.as_posix()}")
    command.upgrade(cfg, "head")

    settings = Settings(
        data_dir=tmp_path,
        auth_token=TEST_TOKEN,
        dev_mode=False,
    )
    app = create_app(
        settings,
        shutdown_callback=lambda: None,
        secret_store=InMemorySecretStore(),
    )
    with TestClient(app, headers=AUTH_HEADERS) as client:
        yield client
    app.state.engine.dispose()
