from fastapi import APIRouter, HTTPException, Query, Header, Depends
from veridevice.models.pydantic_models import (
    AuditLogListResponse,
    AuditLog as AuditLogPydantic,
    PolicyCreateRequest,
)
from veridevice.core.database import get_db, D1Database, BindingD1Database, LocalSQLiteDatabase
from typing import Optional, List, Union
import uuid
import json

router = APIRouter(
    prefix="/admin",
    tags=["admin"],
)

@router.get("/audit-logs", response_model=AuditLogListResponse)
async def list_audit_logs(
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
    device_id: Optional[uuid.UUID] = Query(None),
    actor_id: Optional[str] = Query(None),
    action_type: Optional[str] = Query(None),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    x_organization_id: Optional[uuid.UUID] = Header(None),
    db: Union[D1Database, BindingD1Database, LocalSQLiteDatabase] = Depends(get_db)
):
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

    query = "SELECT * FROM AuditLog WHERE organization_id = ?"
    params = [org_id]

    if device_id:
        query += " AND target_device_id = ?"
        params.append(str(device_id))
    if actor_id:
        query += " AND actor_id = ?"
        params.append(actor_id)
    if action_type:
        query += " AND action_type = ?"
        params.append(action_type)

    count_query = f"SELECT COUNT(*) as total FROM ({query})"
    async with db.execute(count_query, params) as cursor:
        row = await cursor.fetchone()
        total = row["total"]

    query += " ORDER BY timestamp DESC LIMIT ? OFFSET ?"
    params.extend([limit, (page - 1) * limit])

    logs = []
    async with db.execute(query, params) as cursor:
        async for row in cursor:
            logs.append(AuditLogPydantic(
                id=row["id"],
                actor_id=row["actor_id"],
                action_type=row["action_type"],
                target_device_id=row["target_device_id"],
                result=row["result"],
                source_ip=row["source_ip"],
                metadata=json.loads(row["metadata"]) if row["metadata"] else None,
                timestamp=row["timestamp"]
            ))

    return {
        "logs": logs,
        "pagination": {
            "page": page,
            "limit": limit,
            "total": total,
            "total_pages": (total + limit - 1) // limit,
        },
    }

@router.post("/policies")
async def create_policy(
    policy_req: PolicyCreateRequest, 
    x_organization_id: Optional[uuid.UUID] = Header(None),
    db: Union[D1Database, BindingD1Database, LocalSQLiteDatabase] = Depends(get_db)
):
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

    policy_id = str(uuid.uuid4())
    await db.execute(
        "INSERT INTO Policy (id, organization_id, name, rules, priority, enabled) VALUES (?, ?, ?, ?, ?, ?)",
        (policy_id, org_id, policy_req.name, json.dumps(policy_req.rules), policy_req.priority, 1 if policy_req.enabled else 0)
    )
    await db.commit()

    async with db.execute("SELECT * FROM Policy WHERE id = ?", (policy_id,)) as cursor:
        policy = await cursor.fetchone()

    return {
        "policy_id": policy["id"],
        "name": policy["name"],
        "created_at": policy["created_at"]
    }
