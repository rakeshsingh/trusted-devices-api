from fastapi import APIRouter, HTTPException, Header, Depends
from veridevice.models.pydantic_models import (
    WebhookRegisterRequest,
    WebhookResponse,
)
from veridevice.core.database import get_db, D1Database, BindingD1Database, LocalSQLiteDatabase
from typing import Optional, Union
import uuid
import json

router = APIRouter(
    prefix="/webhooks",
    tags=["webhooks"],
)

@router.post("", response_model=WebhookResponse, status_code=201)
async def register_webhook(
    webhook_req: WebhookRegisterRequest, 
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

    webhook_id = str(uuid.uuid4())
    await db.execute(
        "INSERT INTO Webhook (id, organization_id, url, events, secret, is_active) VALUES (?, ?, ?, ?, ?, ?)",
        (webhook_id, org_id, webhook_req.url, json.dumps(webhook_req.events), webhook_req.secret, 1)
    )
    await db.commit()
    
    return WebhookResponse(
        webhook_id=webhook_id,
        url=webhook_req.url,
        status="active"
    )
