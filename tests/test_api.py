import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    with TestClient(app) as test_client:
        yield test_client


def search(client, *values):
    params = dict(zip(["location", "department", "category", "subcategory"], values))
    return [row["sku"] for row in client.get("/api/v1/sku", params=params).json()]


def test_seeded_locations(client):
    names = [row["name"] for row in client.get("/api/v1/location").json()]
    assert names == ["Perimeter", "Center"]


def test_sku_search(client):
    assert search(client, "Perimeter", "Bakery", "Bakery Bread", "Bagels") == [1, 14]
    assert search(client, "center", "frozen", "frozen bake", "bread or dough products frozen") == [5, 18]
    assert search(client, "Center", "Bakery", "Bakery Bread", "Bagels") == []


def test_crud_at_every_level(client):
    url = "/api/v1"
    created = []
    for level in ["location", "department", "category", "subcategory"]:
        url += f"/{level}"
        response = client.post(url, json={"name": f"New {level}"})
        assert response.status_code == 201
        assert client.post(url, json={"name": f"new {level}"}).status_code == 409
        url += f"/{response.json()['id']}"
        created.append(url)
        assert client.put(url, json={"name": level, "description": "d"}).status_code == 200
        assert client.get(url).json()["description"] == "d"

    assert client.delete(created[0]).status_code == 204
    for url in created:  # children are removed with their parent
        assert client.get(url).status_code == 404


def test_bad_requests(client):
    # department 1 belongs to location 1, not location 2
    assert client.get("/api/v1/location/1/department/1").status_code == 200
    assert client.get("/api/v1/location/2/department/1").status_code == 404
    assert client.get("/api/v1/location/2/department/1/category").status_code == 404
    assert client.get("/api/v1/location/abc").status_code == 422
    assert client.get(f"/api/v1/location/{10**30}").status_code == 422
    assert client.post("/api/v1/location", json={"name": "  "}).status_code == 422


def test_restart_keeps_changes(client):
    client.delete("/api/v1/location/1")
    with TestClient(app) as restarted:
        assert len(restarted.get("/api/v1/location").json()) == 1
