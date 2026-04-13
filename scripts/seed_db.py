import asyncio
import sqlite3
import uuid
import os
import hashlib
import json
from datetime import datetime, timedelta

async def seed_data():
    DB_PATH = os.path.join(os.getcwd(), "db.sqlite3")
    print(f"Seeding database at: {DB_PATH}")
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # 1. Organization
    org_id = str(uuid.uuid4())
    org_name = "Acme Corp"
    cursor.execute(
        "INSERT INTO Organization (id, name, data_residency, settings) VALUES (?, ?, ?, ?)",
        (org_id, org_name, "US", json.dumps({"allow_byod": True}))
    )
    print(f"Seeded organization: {org_name} ({org_id})")
    
    # 2. API Key
    api_key_id = str(uuid.uuid4())
    key_prefix = "vd_pk_" + str(uuid.uuid4())[:8]
    raw_key = "vd_sk_" + str(uuid.uuid4()).replace("-", "")
    key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
    cursor.execute(
        "INSERT INTO ApiKey (id, organization_id, key_hash, key_prefix, name, scopes, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (api_key_id, org_id, key_hash, key_prefix, "Default API Key", json.dumps(["admin", "read", "write"]), "ACTIVE")
    )
    print(f"Seeded API Key: {key_prefix}... (Secret: {raw_key})")

    # 3. Policy
    policy_id = str(uuid.uuid4())
    cursor.execute(
        "INSERT INTO Policy (id, organization_id, name, rules, priority, enabled) VALUES (?, ?, ?, ?, ?, ?)",
        (policy_id, org_id, "Default Security Policy", json.dumps({"min_os_version": "12.0", "require_encryption": True}), 0, 1)
    )
    print(f"Seeded Policy: Default Security Policy")

    # 4. Device
    device_id = str(uuid.uuid4())
    serial_number = "ABC123XYZ"
    serial_hash = hashlib.sha256(serial_number.encode()).hexdigest()
    fingerprint = hashlib.sha256(f"{serial_number}-fingerprint".encode()).hexdigest()
    cursor.execute(
        "INSERT INTO Device (id, organization_id, device_name, serial_number_hash, fingerprint, platform, platform_version, trust_status) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (device_id, org_id, "Work Laptop", serial_hash, fingerprint, "macos", "14.2.1", "TRUSTED")
    )
    print(f"Seeded Device: Work Laptop ({device_id})")

    # 5. Device Owner
    owner_id = str(uuid.uuid4())
    user_email = "admin@acme.com"
    cursor.execute(
        "INSERT INTO DeviceOwner (id, device_id, user_email, is_primary) VALUES (?, ?, ?, ?)",
        (owner_id, device_id, user_email, 1)
    )
    print(f"Seeded Device Owner: {user_email}")

    # 6. Device Credential
    cred_id = str(uuid.uuid4())
    public_key = "dummy_public_key_pem_format"
    cursor.execute(
        "INSERT INTO DeviceCredential (id, device_id, credential_id, public_key, attestation_format, status) VALUES (?, ?, ?, ?, ?, ?)",
        (str(uuid.uuid4()), device_id, cred_id, public_key, "none", "ACTIVE")
    )
    print(f"Seeded Device Credential: {cred_id}")

    # 7. Device Telemetry
    telemetry_id = str(uuid.uuid4())
    cursor.execute(
        "INSERT INTO DeviceTelemetryHistory (id, device_id, os_family, os_version, disk_encrypted, firewall_enabled, security_agents) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (telemetry_id, device_id, "macos", "14.2.1", 1, 1, json.dumps(["crowdstrike", "jamf"]))
    )
    print(f"Seeded Device Telemetry")

    conn.commit()
    conn.close()
    print("\nDatabase seeding completed successfully.")
    print("-" * 40)
    print(f"Org ID:    {org_id}")
    print(f"API Key:   {raw_key}")
    print(f"Device ID: {device_id}")
    print(f"User:      {user_email}")
    print("-" * 40)
    
    return org_id

if __name__ == "__main__":
    asyncio.run(seed_data())
