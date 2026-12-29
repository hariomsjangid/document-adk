import os
os.environ["AUTH_MODE"] = "dev"
os.environ["ENVIRONMENT"] = "local"
os.environ["ELASTICSEARCH_URL"] = ""
os.environ["CLICKHOUSE_URL"] = ""
os.environ["REDIS_URL"] = ""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient
from doc_platform import db
from doc_platform.config import settings
from doc_platform.api import app

@pytest.fixture
def client(tmp_path, monkeypatch):
    engine = create_engine("sqlite:///" + str(tmp_path / "test.db"), connect_args={"check_same_thread":False})
    monkeypatch.setattr(db, "engine", engine)
    monkeypatch.setattr(db, "Session", sessionmaker(engine, expire_on_commit=False))
    monkeypatch.setattr(settings(), "object_dir", str(tmp_path / "objects"))
    db.Base.metadata.create_all(engine)
    with TestClient(app) as c: yield c
    engine.dispose()

@pytest.fixture
def alice(): return {"Authorization":"Bearer dev-alice"}
