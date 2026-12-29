"""Shared Pytest fixtures using an isolated temporary SQLite database."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

os.environ["APP_ENV"] = "test"
os.environ["SECRET_KEY"] = "test-secret-key-for-pytest-suite-only-1234567890"

import app.database.models  # noqa: F401
from app.database.base import Base
from app.database.session import reconfigure_engine, session_scope
from app.main import create_app
from data_pipeline.pipeline import seed_reference_catalogs


@pytest.fixture()
def test_db_url(tmp_path: Path) -> str:
    db_path = tmp_path / "test_employment.db"
    url = f"sqlite:///{db_path.as_posix()}"
    eng = reconfigure_engine(url)
    Base.metadata.create_all(bind=eng)
    with session_scope() as db:
        seed_reference_catalogs(db)
    yield url
    eng.dispose()


@pytest.fixture()
def client(test_db_url: str) -> TestClient:
    app = create_app()
    with TestClient(app) as c:
        yield c
