from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))  # make `datagen` importable

os.environ.setdefault("RUN_WORKER", "false")
os.environ.setdefault("OCR_ENGINE", "mock")


@pytest.fixture()
def db(tmp_path, monkeypatch):
    """Fresh SQLite database (schema via metadata.create_all) with reference data."""
    from app import db as dbmod
    from app.config import get_settings
    from app.db import Base
    from app.seed import seed_reference

    url = f"sqlite:///{tmp_path / 'test.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()
    dbmod.configure(url)
    Base.metadata.create_all(dbmod.engine)
    session = dbmod.SessionLocal()
    seed_reference(session)
    yield session
    session.close()
    dbmod.engine.dispose()
    get_settings.cache_clear()


@pytest.fixture()
def client(db):
    from fastapi.testclient import TestClient

    from app.main import create_app

    return TestClient(create_app())


@pytest.fixture()
def auth(client):
    r = client.post("/api/auth/login", json={"email": "admin@nirmaan.local", "password": "admin123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
