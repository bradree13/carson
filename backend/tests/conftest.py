from __future__ import annotations

from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from carson.db import init_db
from carson.main import create_app


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_file = tmp_path / "test_carson.db"
    monkeypatch.setenv("CARSON_DB_PATH", str(db_file))
    init_db(db_file)
    app = create_app()
    with TestClient(app) as c:
        yield c
