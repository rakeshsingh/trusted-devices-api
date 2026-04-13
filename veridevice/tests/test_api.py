import pytest
from httpx import AsyncClient, ASGITransport
from veridevice.main import app
from veridevice.core.config import settings
from veridevice.core.database import init_db, LocalSQLiteDatabase, get_db
import veridevice.core.database
import uuid
import os


@pytest.fixture(scope="session", autouse=True)
def set_test_env():
    os.environ["PYTEST_RUNNING"] = "true"
    # Use local sqlite if D1 is not configured
    is_d1 = settings.cf_account_id and settings.cf_api_token
    if not is_d1:
        settings.database_url = "sqlite://test_db.sqlite3"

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
    
    is_d1 = settings.cf_account_id and settings.cf_api_token
    test_db = "test_db.sqlite3"
    if not is_d1 and os.path.exists(test_db):
        os.remove(test_db)

@pytest.fixture(autouse=True)
async def setup_organization(db):
    await db.execute("DELETE FROM AuditLog")
    await db.execute("DELETE FROM DeviceCredential")
    await db.execute("DELETE FROM DeviceOwner")
    await db.execute("DELETE FROM DeviceTelemetryHistory")
    await db.execute("DELETE FROM Device")
    await db.execute("DELETE FROM Organization")
    await db.execute(
        "INSERT INTO Organization (id, name, data_residency) VALUES (?, ?, ?)",
        (str(uuid.uuid4()), "Test Organization", "US")
    )

@pytest.mark.asyncio
async def test_register_device(client: AsyncClient):
    response = await client.post(
        "/api/v1/devices/register",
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
    # Ensure device_id is a valid UUID
    uuid.UUID(data["device_id"])
    assert data["credential_id"] == "cred_123"

@pytest.mark.asyncio
async def test_list_devices(client: AsyncClient):
    await client.post(
        "/api/v1/devices/register",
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
    response = await client.get("/api/v1/devices")
    assert response.status_code == 200
    data = response.json()
    assert "devices" in data
    assert "pagination" in data
    assert len(data["devices"]) == 1
    assert data["devices"][0]["device_name"] == "Test MacBook Pro"


@pytest.mark.asyncio
async def test_device_details(client: AsyncClient):
    reg_response = await client.post(
        "/api/v1/devices/register",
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
    data = reg_response.json()
    device_id = data["device_id"]
    # Ensure device_id is a valid UUID
    uuid.UUID(device_id)

    response = await client.get(f"/api/v1/devices/{device_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == device_id
    # Ensure data["id"] is a valid UUID
    uuid.UUID(data["id"])
    assert data["device_name"] == "Test MacBook Pro 2"
    assert len(data["credentials"]) == 1
    assert data["credentials"][0]["id"] == "cred_2"


@pytest.mark.asyncio
async def test_admin_actions(client: AsyncClient, db):
    reg_response = await client.post(
        "/api/v1/devices/register",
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
    data = reg_response.json()
    device_id = data["device_id"]
    # Ensure device_id is a valid UUID
    uuid.UUID(device_id)

    # Approve
    response = await client.post(
        f"/api/v1/admin/devices/{device_id}/action",
        json={"action": "APPROVE", "reason": "Test approval"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["new_status"] == "TRUSTED"
    # Ensure audit_log_id is also a valid UUID
    uuid.UUID(data["audit_log_id"])

    async with db.execute("SELECT id, trust_status FROM Device WHERE id = ?", (device_id,)) as cursor:
        device = await cursor.fetchone()
        # Ensure ID in database is a valid UUID
        uuid.UUID(device["id"])
        assert device["trust_status"] == "TRUSTED"

    # Revoke
    response = await client.post(
        f"/api/v1/admin/devices/{device_id}/action",
        json={"action": "REVOKE", "reason": "Test revocation"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["new_status"] == "REVOKED"
    
    async with db.execute("SELECT trust_status FROM Device WHERE id = ?", (device_id,)) as cursor:
        device = await cursor.fetchone()
        assert device["trust_status"] == "REVOKED"


@pytest.mark.asyncio
async def test_fingerprint_collision(client: AsyncClient):
    await client.post(
        "/api/v1/devices/register",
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
        "/api/v1/devices/register",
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
    data = response.json()
    assert data["detail"]["error"]["code"] == "FINGERPRINT_COLLISION"
    # Ensure existing_device_id is a valid UUID
    uuid.UUID(data["detail"]["error"]["existing_device_id"])
    assert "FINGERPRINT_COLLISION" in response.text

@pytest.mark.asyncio
async def test_telemetry(client: AsyncClient):
    reg_response = await client.post(
        "/api/v1/devices/register",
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
    # Ensure device_id is a valid UUID
    uuid.UUID(device_id)

    response = await client.post(
        f"/api/v1/devices/{device_id}/telemetry",
        json={
            "os_version": "14.4.1",
            "disk_encrypted": True,
            "firewall_enabled": True,
            "security_agents": {"crowdstrike": {"status": "running", "version": "7.2.1"}}
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "accepted"

@pytest.mark.asyncio
async def test_evaluation(client: AsyncClient):
    reg_response = await client.post(
        "/api/v1/devices/register",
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
    # Ensure device_id is a valid UUID
    uuid.UUID(device_id)

    # Not trusted yet
    response = await client.post(
        "/api/v1/evaluations/check",
        json={
            "user_email": "john.doe@example.com",
            "device_fingerprint": "fingerprint_eval",
            "context": {"ip_address": "1.1.1.1"}
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert data["decision"] == "DENY"
    if data["device_id"]:
        uuid.UUID(data["device_id"])

    # Approve
    await client.post(
        f"/api/v1/admin/devices/{device_id}/action",
        json={"action": "APPROVE", "reason": "Test approval"},
    )

    # Now trusted
    response = await client.post(
        "/api/v1/evaluations/check",
        json={
            "user_email": "john.doe@example.com",
            "device_fingerprint": "fingerprint_eval",
            "context": {"ip_address": "1.1.1.1"}
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert data["decision"] == "ALLOW"
    assert data["trust_score"] == 100
    assert data["device_id"] == device_id
    # Ensure device_id in response is a valid UUID
    uuid.UUID(data["device_id"])

@pytest.mark.asyncio
async def test_audit_logs(client: AsyncClient):
    # Trigger an action that creates a log
    reg_response = await client.post(
        "/api/v1/devices/register",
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
    device_id = reg_response.json()["device_id"]
    uuid.UUID(device_id)

    response = await client.get("/api/v1/admin/audit-logs")
    assert response.status_code == 200
    data = response.json()
    assert "logs" in data
    assert len(data["logs"]) > 0
    # Ensure first log has a valid UUID for id and potentially target_device_id
    first_log = data["logs"][0]
    uuid.UUID(first_log["id"])
    if first_log["target_device_id"]:
        uuid.UUID(first_log["target_device_id"])
