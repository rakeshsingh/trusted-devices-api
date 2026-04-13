import pytest
from httpx import AsyncClient, ASGITransport
from veridevice.main import app
from veridevice.core.config import settings
from veridevice.core.database import init_db, Database, get_db
import veridevice.core.database
import uuid
import os


@pytest.fixture(scope="session", autouse=True)
def set_test_env():
    os.environ["PYTEST_RUNNING"] = "true"
    settings.database_url = "sqlite://test_api_db.sqlite3"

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
    
    test_db = "test_api_db.sqlite3"
    if os.path.exists(test_db):
        os.remove(test_db)

@pytest.fixture(autouse=True)
async def setup_organization(db):
    await db.execute("DELETE FROM AuditLog")
    await db.execute("DELETE FROM DeviceCredential")
    await db.execute("DELETE FROM DeviceOwner")
    await db.execute("DELETE FROM DeviceTelemetryHistory")
    await db.execute("DELETE FROM Device")
    await db.execute("DELETE FROM Organization")
    
    org_id = str(uuid.uuid4())
    await db.execute(
        "INSERT INTO Organization (id, name, data_residency) VALUES (?, ?, ?)",
        (org_id, "Test Organization", "US")
    )
    await db.commit()
    return org_id

@pytest.mark.asyncio
async def test_register_device(client: AsyncClient, setup_organization: str):
    org_id = setup_organization
    response = await client.post(
        f"/api/v1/organizations/{org_id}/devices/register",
        json={
            "device_name": "Test MacBook Pro",
            "serial_number": "C02TEST",
            "platform": "macos",
            "platform_version": "14.2.1",
            "fingerprint": "a1b2c3d4e5f6",
            "public_key_attestation": {
                "credential_id": "cred_123",
                "public_key": "base64_pubkey",
                "attestation_format": "packed",
                "attestation_object": "base64_obj"
            }
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["status"] == "PENDING"
    assert "device_id" in data
    uuid.UUID(data["device_id"])
    assert data["credential_id"] == "cred_123"

@pytest.mark.asyncio
async def test_list_devices(client: AsyncClient, setup_organization: str):
    org_id = setup_organization
    await client.post(
        f"/api/v1/organizations/{org_id}/devices/register",
        json={
            "device_name": "Test MacBook Pro",
            "serial_number": "C02TEST_LIST",
            "platform": "macos",
            "platform_version": "14.2.1",
            "fingerprint": "a1b2c3d4e5f6_list",
            "public_key_attestation": {
                "credential_id": "cred_list",
                "public_key": "base64_pubkey",
                "attestation_format": "packed",
                "attestation_object": "base64_obj"
            }
        },
    )
    response = await client.get(f"/api/v1/organizations/{org_id}/devices")
    assert response.status_code == 200
    data = response.json()
    assert "devices" in data
    assert len(data["devices"]) == 1
    assert data["devices"][0]["device_name"] == "Test MacBook Pro"


@pytest.mark.asyncio
async def test_device_details(client: AsyncClient, setup_organization: str):
    org_id = setup_organization
    reg_response = await client.post(
        f"/api/v1/organizations/{org_id}/devices/register",
        json={
            "device_name": "Test MacBook Pro 2",
            "serial_number": "C02TEST2",
            "platform": "macos",
            "platform_version": "14.2.1",
            "fingerprint": "a1b2c3d4e5f7",
            "public_key_attestation": {
                "credential_id": "cred_2",
                "public_key": "base64_pubkey",
                "attestation_format": "packed",
                "attestation_object": "base64_obj"
            }
        },
    )
    device_id = reg_response.json()["device_id"]

    response = await client.get(f"/api/v1/organizations/{org_id}/devices/{device_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == device_id
    assert data["device_name"] == "Test MacBook Pro 2"


@pytest.mark.asyncio
async def test_admin_actions(client: AsyncClient, setup_organization: str, db):
    org_id = setup_organization
    reg_response = await client.post(
        f"/api/v1/organizations/{org_id}/devices/register",
        json={
            "device_name": "Test MacBook Pro 3",
            "serial_number": "C02TEST3",
            "platform": "windows",
            "platform_version": "11",
            "fingerprint": "a1b2c3d4e5f8",
            "public_key_attestation": {
                "credential_id": "cred_3",
                "public_key": "base64_pubkey",
                "attestation_format": "packed",
                "attestation_object": "base64_obj"
            }
        },
    )
    device_id = reg_response.json()["device_id"]

    # Approve
    response = await client.post(
        f"/api/v1/organizations/{org_id}/admin/devices/{device_id}/action",
        json={"action": "APPROVE", "reason": "Test approval"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["new_status"] == "TRUSTED"

    async with db.execute("SELECT trust_status FROM Device WHERE id = ?", (device_id,)) as cursor:
        device = await cursor.fetchone()
        assert device["trust_status"] == "TRUSTED"


@pytest.mark.asyncio
async def test_fingerprint_collision(client: AsyncClient, setup_organization: str):
    org_id = setup_organization
    await client.post(
        f"/api/v1/organizations/{org_id}/devices/register",
        json={
            "device_name": "Test MacBook Pro 4",
            "serial_number": "C02TEST4",
            "platform": "linux",
            "platform_version": "6.1",
            "fingerprint": "a1b2c3d4e5f9",
            "public_key_attestation": {
                "credential_id": "cred_4",
                "public_key": "base64_pubkey",
                "attestation_format": "packed",
                "attestation_object": "base64_obj"
            }
        },
    )

    response = await client.post(
        f"/api/v1/organizations/{org_id}/devices/register",
        json={
            "device_name": "Test MacBook Pro 5",
            "serial_number": "C02TEST5",
            "platform": "linux",
            "platform_version": "6.1",
            "fingerprint": "a1b2c3d4e5f9",
            "public_key_attestation": {
                "credential_id": "cred_5",
                "public_key": "base64_pubkey",
                "attestation_format": "packed",
                "attestation_object": "base64_obj"
            }
        },
    )
    assert response.status_code == 409
    assert "FINGERPRINT_COLLISION" in response.text

@pytest.mark.asyncio
async def test_telemetry(client: AsyncClient, setup_organization: str):
    org_id = setup_organization
    reg_response = await client.post(
        f"/api/v1/organizations/{org_id}/devices/register",
        json={
            "device_name": "Telemetry Device",
            "serial_number": "C02TELEMETRY",
            "platform": "macos",
            "platform_version": "14.2.1",
            "fingerprint": "fingerprint_telemetry",
            "public_key_attestation": {
                "credential_id": "cred_telemetry",
                "public_key": "base64_pubkey",
                "attestation_format": "packed",
                "attestation_object": "base64_obj"
            }
        },
    )
    device_id = reg_response.json()["device_id"]

    response = await client.post(
        f"/api/v1/organizations/{org_id}/devices/{device_id}/telemetry",
        json={
            "os_version": "14.4.1",
            "disk_encrypted": True,
            "firewall_enabled": True,
            "security_agents": {"crowdstrike": {"status": "running", "version": "7.2.1"}}
        }
    )
    assert response.status_code == 200
    assert response.json()["status"] == "accepted"

@pytest.mark.asyncio
async def test_evaluation(client: AsyncClient, setup_organization: str):
    org_id = setup_organization
    reg_response = await client.post(
        f"/api/v1/organizations/{org_id}/devices/register",
        json={
            "device_name": "Evaluation Device",
            "serial_number": "C02EVAL",
            "platform": "macos",
            "platform_version": "14.2.1",
            "fingerprint": "fingerprint_eval",
            "public_key_attestation": {
                "credential_id": "cred_eval",
                "public_key": "base64_pubkey",
                "attestation_format": "packed",
                "attestation_object": "base64_obj"
            }
        },
    )
    device_id = reg_response.json()["device_id"]

    # Not trusted yet
    response = await client.post(
        f"/api/v1/organizations/{org_id}/evaluations/check",
        json={
            "user_email": "john.doe@example.com",
            "device_fingerprint": "fingerprint_eval",
            "context": {"ip_address": "1.1.1.1"}
        }
    )
    assert response.status_code == 200
    assert response.json()["decision"] == "DENY"

    # Approve
    await client.post(
        f"/api/v1/organizations/{org_id}/admin/devices/{device_id}/action",
        json={"action": "APPROVE", "reason": "Test approval"},
    )

    # Now trusted
    response = await client.post(
        f"/api/v1/organizations/{org_id}/evaluations/check",
        json={
            "user_email": "john.doe@example.com",
            "device_fingerprint": "fingerprint_eval",
            "context": {"ip_address": "1.1.1.1"}
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert data["decision"] == "ALLOW"
    assert data["device_id"] == device_id

@pytest.mark.asyncio
async def test_audit_logs(client: AsyncClient, setup_organization: str):
    org_id = setup_organization
    await client.post(
        f"/api/v1/organizations/{org_id}/devices/register",
        json={
            "device_name": "Audit Device",
            "serial_number": "C02AUDIT",
            "platform": "macos",
            "platform_version": "14.2.1",
            "fingerprint": "fingerprint_audit",
            "public_key_attestation": {
                "credential_id": "cred_audit",
                "public_key": "base64_pubkey",
                "attestation_format": "packed",
                "attestation_object": "base64_obj"
            }
        },
    )

    response = await client.get(f"/api/v1/organizations/{org_id}/admin/audit-logs")
    assert response.status_code == 200
    data = response.json()
    assert "logs" in data
    assert len(data["logs"]) > 0

@pytest.mark.asyncio
async def test_organization_isolation(client: AsyncClient, db):
    # Create two orgs
    org1_id = str(uuid.uuid4())
    org2_id = str(uuid.uuid4())
    await db.execute("INSERT INTO Organization (id, name, data_residency) VALUES (?, ?, ?)", (org1_id, "Org 1", "US"))
    await db.execute("INSERT INTO Organization (id, name, data_residency) VALUES (?, ?, ?)", (org2_id, "Org 2", "US"))
    await db.commit()

    # Register device in org 1
    reg_resp = await client.post(
        f"/api/v1/organizations/{org1_id}/devices/register",
        json={
            "device_name": "Org 1 Device",
            "serial_number": "SN1",
            "platform": "macos",
            "platform_version": "14.2.1",
            "fingerprint": "fp1",
            "public_key_attestation": {
                "credential_id": "cred1",
                "public_key": "pub1",
                "attestation_format": "none",
                "attestation_object": "obj1"
            }
        },
    )
    device_id = reg_resp.json()["device_id"]

    # Try to access org 1 device from org 2 path
    response = await client.get(f"/api/v1/organizations/{org2_id}/devices/{device_id}")
    assert response.status_code == 404
    assert response.json()["detail"] == "Device not found in this organization"

    # Try to access org 1 device from org 1 path
    response = await client.get(f"/api/v1/organizations/{org1_id}/devices/{device_id}")
    assert response.status_code == 200
    assert response.json()["device_name"] == "Org 1 Device"
