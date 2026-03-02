from fastapi import APIRouter, HTTPException, Query, Header, Request, Depends
from hashlib import sha256
from veridevice.models.pydantic_models import (
    DeviceRegisterRequest,
    DeviceRegisterResponse,
    DeviceList,
    DeviceDetail,
    AdminActionRequest,
    Device,
    TelemetryRequest,
    TelemetryResponse,
    DeviceTransferRequest,
    DeviceCredentialRevokeRequest,
    TrustStatus,
)
from veridevice.core.database import get_db, D1Database, BindingD1Database, LocalSQLiteDatabase
from typing import List, Optional, Union
import logging
import uuid
import datetime
import json


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/devices",
    tags=["devices"],
)

admin_router = APIRouter(
    prefix="/admin/devices",
    tags=["admin"],
)


@router.post("/register", response_model=DeviceRegisterResponse, status_code=201)
async def register_device(
    request: Request,
    device_registration: DeviceRegisterRequest,
    x_organization_id: Optional[uuid.UUID] = Header(None),
    db: Union[D1Database, BindingD1Database, LocalSQLiteDatabase] = Depends(get_db)
):
    try:
        if not x_organization_id:
            async with db.execute("SELECT id FROM Organization LIMIT 1") as cursor:
                row = await cursor.fetchone()
                if not row:
                     raise HTTPException(status_code=400, detail="Organization context required for registration")
                org_id = row["id"]
        else:
            async with db.execute("SELECT id FROM Organization WHERE id = ?", (str(x_organization_id),)) as cursor:
                row = await cursor.fetchone()
                if not row:
                    raise HTTPException(status_code=404, detail="Organization not found")
                org_id = row["id"]

        serial_number_hash = sha256(device_registration.serial_number.encode()).hexdigest()

        async with db.execute(
            "SELECT id, fingerprint_collision_count FROM Device WHERE fingerprint = ? AND organization_id = ?",
            (device_registration.fingerprint, org_id)
        ) as cursor:
            existing_device = await cursor.fetchone()

        if existing_device:
            # According to spec 4.1.A response 409
            raise HTTPException(
                status_code=409,
                detail={
                    "error": {
                        "code": "FINGERPRINT_COLLISION",
                        "message": "Device fingerprint already exists",
                        "existing_device_id": str(existing_device["id"]),
                        "collision_count": existing_device["fingerprint_collision_count"] + 1,
                    }
                },
            )

        device_id = str(uuid.uuid4())
        await db.execute(
            "INSERT INTO Device (id, organization_id, device_name, serial_number_hash, fingerprint, platform, platform_version, trust_status) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (device_id, org_id, device_registration.device_name, serial_number_hash, device_registration.fingerprint, device_registration.platform, device_registration.platform_version, "PENDING")
        )

        # Create credential
        credential_uuid = str(uuid.uuid4())
        await db.execute(
            "INSERT INTO DeviceCredential (id, device_id, credential_id, public_key, attestation_format, status) VALUES (?, ?, ?, ?, ?, ?)",
            (credential_uuid, device_id, device_registration.public_key_attestation.credential_id, device_registration.public_key_attestation.public_key, device_registration.public_key_attestation.attestation_format, "ACTIVE")
        )

        # Audit Log
        audit_id = str(uuid.uuid4())
        await db.execute(
            "INSERT INTO AuditLog (id, organization_id, actor_id, actor_type, action_type, target_device_id, target_resource, result, source_ip) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (audit_id, org_id, "user@example.com", "USER", "DEVICE_REGISTERED", device_id, device_id, "SUCCESS", request.client.host if request.client else "unknown")
        )
        
        await db.commit()

        return DeviceRegisterResponse(
            device_id=device_id,
            status="PENDING",
            message="Device registered. Waiting for admin approval.",
            credential_id=device_registration.public_key_attestation.credential_id,
        )
    except Exception as e:
        logger.exception(f"Error registering device: {str(e)}")
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(status_code=500, detail="Internal server error during registration")


@router.get("", response_model=DeviceList)
async def list_devices(
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
    status: TrustStatus = Query(None),
    owner_email: str = Query(None),
    sort: str = Query("created_at"),
    order: str = Query("desc"),
    x_organization_id: Optional[uuid.UUID] = Header(None),
    db: Union[D1Database, BindingD1Database, LocalSQLiteDatabase] = Depends(get_db)
):
    try:
        if not x_organization_id:
            async with db.execute("SELECT id FROM Organization LIMIT 1") as cursor:
                row = await cursor.fetchone()
                if not row:
                     raise HTTPException(status_code=404, detail="Organization not found")
                org_id = row["id"]
        else:
            async with db.execute("SELECT id FROM Organization WHERE id = ?", (str(x_organization_id),)) as cursor:
                row = await cursor.fetchone()
                if not row:
                    raise HTTPException(status_code=404, detail="Organization not found")
                org_id = row["id"]

        query = "SELECT d.* FROM Device d"
        params = []
        where_clauses = ["d.organization_id = ?"]
        params.append(org_id)

        if status:
            where_clauses.append("d.trust_status = ?")
            params.append(status.value)
        if owner_email:
            query += " JOIN DeviceOwner o ON d.id = o.device_id"
            where_clauses.append("o.user_email = ?")
            params.append(owner_email)

        query += " WHERE " + " AND ".join(where_clauses)
        
        count_query = f"SELECT COUNT(*) as total FROM ({query})"
        async with db.execute(count_query, params) as cursor:
            row = await cursor.fetchone()
            total = row["total"]

        # Sanitize sort column to prevent SQL injection
        allowed_sorts = ["created_at", "device_name", "platform", "trust_status", "last_seen_at"]
        if sort not in allowed_sorts:
            sort = "created_at"
        
        if order.lower() not in ["asc", "desc"]:
            order = "desc"

        query += f" ORDER BY d.{sort} {order} LIMIT ? OFFSET ?"
        params.extend([limit, (page - 1) * limit])

        device_list = []
        async with db.execute(query, params) as cursor:
            async for row in cursor:
                # Get primary owner for each device
                async with db.execute("SELECT user_email FROM DeviceOwner WHERE device_id = ? AND is_primary = 1 LIMIT 1", (row["id"],)) as owner_cursor:
                    owner_row = await owner_cursor.fetchone()
                    primary_owner_email = owner_row["user_email"] if owner_row else None

                device_list.append(
                    Device(
                        id=row["id"],
                        device_name=row["device_name"],
                        platform=row["platform"],
                        trust_status=row["trust_status"],
                        last_seen_at=row["last_seen_at"],
                        owner_email=primary_owner_email,
                    )
                )

        return {
            "devices": device_list,
            "pagination": {
                "page": page,
                "limit": limit,
                "total": total,
                "total_pages": (total + limit - 1) // limit,
            },
        }
    except Exception as e:
        logger.exception(f"Error listing devices: {str(e)}")
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(status_code=500, detail="Internal server error during device listing")


@router.get("/{device_id}", response_model=DeviceDetail)
async def get_device_details(
    device_id: uuid.UUID, 
    x_organization_id: Optional[uuid.UUID] = Header(None),
    db: Union[D1Database, BindingD1Database, LocalSQLiteDatabase] = Depends(get_db)
):
    try:
        async with db.execute("SELECT * FROM Device WHERE id = ?", (str(device_id),)) as cursor:
            device = await cursor.fetchone()
        
        if not device:
            raise HTTPException(status_code=404, detail="Device not found")

        if x_organization_id and device["organization_id"] != str(x_organization_id):
            raise HTTPException(
                status_code=403, detail="Access denied to this organization's device"
            )

        # Fetch owners
        owners = []
        async with db.execute("SELECT user_email, is_primary, assigned_at FROM DeviceOwner WHERE device_id = ?", (str(device_id),)) as cursor:
            async for row in cursor:
                owners.append({
                    "email": row["user_email"],
                    "is_primary": bool(row["is_primary"]),
                    "assigned_at": row["assigned_at"]
                })

        # Fetch credentials
        credentials = []
        async with db.execute("SELECT credential_id, attestation_format, status, created_at, expires_at FROM DeviceCredential WHERE device_id = ?", (str(device_id),)) as cursor:
            async for row in cursor:
                credentials.append({
                    "id": row["credential_id"],
                    "attestation_format": row["attestation_format"],
                    "status": row["status"],
                    "created_at": row["created_at"],
                    "expires_at": row["expires_at"]
                })

        # Fetch latest telemetry
        async with db.execute("SELECT os_version, disk_encrypted, firewall_enabled, reported_at FROM DeviceTelemetryHistory WHERE device_id = ? ORDER BY reported_at DESC LIMIT 1", (str(device_id),)) as cursor:
            latest_telemetry_row = await cursor.fetchone()
        
        latest_telemetry = None
        if latest_telemetry_row:
            latest_telemetry = {
                "os_version": latest_telemetry_row["os_version"],
                "disk_encrypted": bool(latest_telemetry_row["disk_encrypted"]),
                "firewall_enabled": bool(latest_telemetry_row["firewall_enabled"]),
                "reported_at": latest_telemetry_row["reported_at"],
            }

        return DeviceDetail(
            id=device["id"],
            device_name=device["device_name"],
            platform=device["platform"],
            platform_version=device["platform_version"],
            trust_status=device["trust_status"],
            created_at=device["created_at"],
            owners=owners,
            credentials=credentials,
            latest_telemetry=latest_telemetry,
            last_seen_at=device["last_seen_at"],
        )
    except Exception as e:
        logger.exception(f"Error getting device details: {str(e)}")
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(status_code=500, detail="Internal server error during device detail retrieval")


@router.post("/{device_id}/telemetry", response_model=TelemetryResponse)
async def send_telemetry(
    device_id: uuid.UUID,
    telemetry: TelemetryRequest,
    x_device_signature: str = Header(None),
    db: Union[D1Database, BindingD1Database, LocalSQLiteDatabase] = Depends(get_db)
):
    try:
        async with db.execute("SELECT platform, trust_status FROM Device WHERE id = ?", (str(device_id),)) as cursor:
            device = await cursor.fetchone()
        
        if not device:
            raise HTTPException(status_code=404, detail="Device not found")

        # In a real app, verify x_device_signature here

        telemetry_id = str(uuid.uuid4())
        await db.execute(
            "INSERT INTO DeviceTelemetryHistory (id, device_id, os_family, os_version, disk_encrypted, firewall_enabled, security_agents) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (telemetry_id, str(device_id), device["platform"], telemetry.os_version, 1 if telemetry.disk_encrypted else 0, 1 if telemetry.firewall_enabled else 0, json.dumps(telemetry.security_agents))
        )

        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        await db.execute("UPDATE Device SET last_seen_at = ? WHERE id = ?", (now, str(device_id)))
        await db.commit()

        return TelemetryResponse(
            status="accepted", next_heartbeat_in=300, trust_status=device["trust_status"]
        )
    except Exception as e:
        logger.exception(f"Error sending telemetry: {str(e)}")
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(status_code=500, detail="Internal server error during telemetry update")


@admin_router.post("/{device_id}/action")
async def device_action(
    request: Request, 
    device_id: uuid.UUID, 
    admin_action: AdminActionRequest,
    db: Union[D1Database, BindingD1Database, LocalSQLiteDatabase] = Depends(get_db)
):
    try:
        async with db.execute("SELECT organization_id, trust_status FROM Device WHERE id = ?", (str(device_id),)) as cursor:
            device = await cursor.fetchone()
        
        if not device:
            raise HTTPException(status_code=404, detail="Device not found")

        previous_status = device["trust_status"]
        new_status = previous_status

        if admin_action.action == "APPROVE":
            new_status = "TRUSTED"
        elif admin_action.action == "REVOKE":
            new_status = "REVOKED"
        elif admin_action.action == "MARK_STALE":
            new_status = "STALE"

        await db.execute("UPDATE Device SET trust_status = ? WHERE id = ?", (new_status, str(device_id)))

        # Audit Log
        audit_id = str(uuid.uuid4())
        await db.execute(
            "INSERT INTO AuditLog (id, organization_id, actor_id, actor_type, action_type, target_device_id, target_resource, result, source_ip, metadata) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (audit_id, device["organization_id"], "admin@example.com", "USER", f"DEVICE_{admin_action.action}", str(device_id), str(device_id), "SUCCESS", request.client.host if request.client else "unknown", json.dumps({"reason": admin_action.reason, "previous_status": previous_status}))
        )
        
        await db.commit()

        return {
            "device_id": str(device_id),
            "previous_status": previous_status,
            "new_status": new_status,
            "audit_log_id": audit_id,
        }
    except Exception as e:
        logger.exception(f"Error performing device action: {str(e)}")
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(status_code=500, detail="Internal server error during device action")


@admin_router.post("/{device_id}/transfer")
async def transfer_ownership(
    request: Request, 
    device_id: uuid.UUID, 
    transfer: DeviceTransferRequest,
    db: Union[D1Database, BindingD1Database, LocalSQLiteDatabase] = Depends(get_db)
):
    try:
        async with db.execute("SELECT organization_id FROM Device WHERE id = ?", (str(device_id),)) as cursor:
            device = await cursor.fetchone()
        
        if not device:
            raise HTTPException(status_code=404, detail="Device not found")

        previous_owner_email = None
        async with db.execute("SELECT id, user_email FROM DeviceOwner WHERE device_id = ? AND is_primary = 1", (str(device_id),)) as cursor:
            async for row in cursor:
                previous_owner_email = row["user_email"]
                if transfer.revoke_previous_owner:
                    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
                    await db.execute("UPDATE DeviceOwner SET revoked_at = ?, is_primary = 0 WHERE id = ?", (now, row["id"]))

        owner_id = str(uuid.uuid4())
        await db.execute(
            "INSERT INTO DeviceOwner (id, device_id, user_email, is_primary) VALUES (?, ?, ?, ?)",
            (owner_id, str(device_id), transfer.new_owner_email, 1)
        )

        # Audit Log
        audit_id = str(uuid.uuid4())
        await db.execute(
            "INSERT INTO AuditLog (id, organization_id, actor_id, actor_type, action_type, target_device_id, target_resource, result, source_ip, metadata) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (audit_id, device["organization_id"], "admin@example.com", "USER", "DEVICE_OWNERSHIP_TRANSFERRED", str(device_id), str(device_id), "SUCCESS", request.client.host if request.client else "unknown", json.dumps({"reason": transfer.reason, "previous_owner": previous_owner_email, "new_owner": transfer.new_owner_email}))
        )
        
        await db.commit()

        return {
            "device_id": str(device_id),
            "previous_owner": previous_owner_email,
            "new_owner": transfer.new_owner_email,
            "audit_log_id": audit_id,
        }
    except Exception as e:
        logger.exception(f"Error transferring ownership: {str(e)}")
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(status_code=500, detail="Internal server error during ownership transfer")


@admin_router.post("/{device_id}/credentials/{credential_id}/revoke")
async def revoke_credential(
    request: Request,
    device_id: uuid.UUID,
    credential_id: str,
    revoke: DeviceCredentialRevokeRequest,
    db: Union[D1Database, BindingD1Database, LocalSQLiteDatabase] = Depends(get_db)
):
    try:
        async with db.execute(
            "SELECT dc.id, d.organization_id FROM DeviceCredential dc JOIN Device d ON dc.device_id = d.id WHERE dc.device_id = ? AND dc.credential_id = ?",
            (str(device_id), credential_id)
        ) as cursor:
            row = await cursor.fetchone()
        
        if not row:
            raise HTTPException(status_code=404, detail="Credential not found")

        await db.execute("UPDATE DeviceCredential SET status = ? WHERE id = ?", ("REVOKED", row["id"]))

        # Audit Log
        audit_id = str(uuid.uuid4())
        await db.execute(
            "INSERT INTO AuditLog (id, organization_id, actor_id, actor_type, action_type, target_device_id, target_resource, result, source_ip, metadata) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (audit_id, row["organization_id"], "admin@example.com", "USER", "CREDENTIAL_REVOKED", str(device_id), credential_id, "SUCCESS", request.client.host if request.client else "unknown", json.dumps({"reason": revoke.reason}))
        )
        
        await db.commit()

        return {
            "credential_id": credential_id,
            "status": "REVOKED",
            "device_can_re_register": True,
        }
    except Exception as e:
        logger.exception(f"Error revoking credential: {str(e)}")
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(status_code=500, detail="Internal server error during credential revocation")
