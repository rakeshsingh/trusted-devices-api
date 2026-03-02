from fastapi import APIRouter, HTTPException, Header, Depends
from veridevice.models.pydantic_models import (
    EvaluationRequest,
    EvaluationResponse,
    EvaluationBatchRequest,
    EvaluationBatchResponse,
    EvaluationBatchResult,
)
from veridevice.core.database import get_db, D1Database, BindingD1Database, LocalSQLiteDatabase
from typing import Optional, Union
import uuid
import json

router = APIRouter(
    prefix="/evaluations",
    tags=["evaluations"],
)

@router.post("/check", response_model=EvaluationResponse)
async def evaluate_access(
    evaluation: EvaluationRequest, 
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

    # Simple logic for MVP: check if device exists and is TRUSTED
    device = None
    if evaluation.device_id:
        async with db.execute("SELECT id, trust_status FROM Device WHERE id = ? AND organization_id = ?", (str(evaluation.device_id), org_id)) as cursor:
            device = await cursor.fetchone()
    elif evaluation.device_fingerprint:
        async with db.execute("SELECT id, trust_status FROM Device WHERE fingerprint = ? AND organization_id = ?", (evaluation.device_fingerprint, org_id)) as cursor:
            device = await cursor.fetchone()

    decision = "DENY"
    trust_score = 0
    reasons = []
    policy_id = None

    if not device:
        reasons.append({"code": "DEVICE_NOT_FOUND", "severity": "critical"})
    elif device["trust_status"] != "TRUSTED":
        reasons.append({"code": "DEVICE_NOT_TRUSTED", "severity": "high", "status": device["trust_status"]})
    else:
        decision = "ALLOW"
        trust_score = 100 # Default for trusted device in MVP
        # In real app, apply policies here

    # Audit Log
    audit_id = str(uuid.uuid4())
    await db.execute(
        "INSERT INTO AuditLog (id, organization_id, actor_id, actor_type, action_type, target_device_id, target_resource, result, source_ip, metadata) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (audit_id, org_id, evaluation.user_email, "SERVICE", "ACCESS_EVALUATED", device["id"] if device else None, evaluation.user_email, "SUCCESS" if decision == "ALLOW" else "DENIED", evaluation.context.get("ip_address", "0.0.0.0"), json.dumps({"decision": decision, "trust_score": trust_score, "reasons": reasons}))
    )
    await db.commit()

    return EvaluationResponse(
        decision=decision,
        trust_score=trust_score,
        device_id=device["id"] if device else None,
        reasons=reasons,
        policy_id=policy_id,
        ttl=3600,
        cached=False
    )

@router.post("/check/batch", response_model=EvaluationBatchResponse)
async def evaluate_access_batch(
    batch: EvaluationBatchRequest, 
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

    results = []
    for item in batch.evaluations:
        # Reusing single evaluation logic (simplified for batch)
        async with db.execute("SELECT trust_status FROM Device WHERE id = ? AND organization_id = ?", (str(item.device_id), org_id)) as cursor:
            device = await cursor.fetchone()
            
        decision = "DENY"
        trust_score = 0
        if device and device["trust_status"] == "TRUSTED":
            decision = "ALLOW"
            trust_score = 100
        
        results.append(EvaluationBatchResult(
            id=item.id,
            decision=decision,
            trust_score=trust_score
        ))
    
    return EvaluationBatchResponse(results=results)
