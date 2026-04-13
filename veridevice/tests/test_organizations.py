import pytest
from httpx import AsyncClient, ASGITransport
from veridevice.main import app
from veridevice.core.config import settings
from veridevice.core.database import init_db, get_db
import uuid
import os

@pytest.fixture(scope="session", autouse=True)
def set_test_env():
    os.environ["PYTEST_RUNNING"] = "true"
    settings.database_url = "sqlite://test_org_db.sqlite3"

@pytest.fixture(scope="module")
async def db():
    async for database in get_db():
        yield database
        break

@pytest.fixture(scope="module")
async def client(db):
    await init_db()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    
    test_db = "test_org_db.sqlite3"
    if os.path.exists(test_db):
        os.remove(test_db)

@pytest.fixture(autouse=True)
async def clear_db(db):
    await db.execute("DELETE FROM Organization")
    await db.commit()

@pytest.mark.asyncio
async def test_create_organization(client: AsyncClient):
    response = await client.post(
        "/api/v1/organizations",
        json={
            "name": "Test Org",
            "data_residency": "US",
            "settings": {"allow_byod": True}
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Test Org"
    assert data["data_residency"] == "US"
    assert data["settings"] == {"allow_byod": True}
    assert "id" in data

@pytest.mark.asyncio
async def test_list_organizations(client: AsyncClient):
    # Create two orgs
    await client.post("/api/v1/organizations", json={"name": "Org 1", "data_residency": "EU"})
    await client.post("/api/v1/organizations", json={"name": "Org 2", "data_residency": "US"})
    
    response = await client.get("/api/v1/organizations")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert any(org["name"] == "Org 1" for org in data)
    assert any(org["name"] == "Org 2" for org in data)

@pytest.mark.asyncio
async def test_get_organization(client: AsyncClient):
    create_resp = await client.post("/api/v1/organizations", json={"name": "Get Org", "data_residency": "APAC"})
    org_id = create_resp.json()["id"]
    
    response = await client.get(f"/api/v1/organizations/{org_id}")
    assert response.status_code == 200
    assert response.json()["name"] == "Get Org"

@pytest.mark.asyncio
async def test_update_organization(client: AsyncClient):
    create_resp = await client.post("/api/v1/organizations", json={"name": "Old Name", "data_residency": "US"})
    org_id = create_resp.json()["id"]
    
    response = await client.patch(
        f"/api/v1/organizations/{org_id}",
        json={"name": "New Name", "settings": {"updated": True}}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "New Name"
    assert data["settings"] == {"updated": True}
    assert data["data_residency"] == "US" # Should remain unchanged
