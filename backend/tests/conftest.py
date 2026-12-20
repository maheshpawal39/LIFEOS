import os, tempfile

_tmp = tempfile.mkdtemp(prefix="lifeos_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["LIFEOS_JWT_SECRET"] = "test-secret"

import pytest
from fastapi.testclient import TestClient

from app.main import app, Base, engine
from app.database import SessionLocal
from app.models import User
from app.main import hash_password


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


@pytest.fixture
def client():
    return TestClient(app)


def register(client, email="a@test.com", name="A"):
    r = client.post("/auth/register", json={"email": email, "password": "secret123", "name": name})
    assert r.status_code == 201, r.text
    data = r.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data


@pytest.fixture
def auth(client):
    headers, data = register(client)
    return headers


@pytest.fixture
def auth2(client):
    headers, _ = register(client, email="b@test.com", name="B")
    return headers
