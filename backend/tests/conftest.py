from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture(scope="session")
def test_client(tmp_path_factory):
    db_file = tmp_path_factory.mktemp("db") / "test_aquavision.db"
    os.environ["AQUAVISION_DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"

    from app.main import app

    with TestClient(app) as client:
        yield client
