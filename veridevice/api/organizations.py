from fastapi import APIRouter, HTTPException, Depends, Query
from veridevice.models.pydantic_models import (
    Organization,
    OrganizationCreate,
    OrganizationUpdate,
)
from veridevice.core.database import get_db, Database
from typing import List, Optional
import uuid
import json
import logging

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/organizations",
    tags=["organizations"],
)

@router.get("", response_model=List[Organization])
async def list_organizations(
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
    db: Database = Depends(get_db)
):
    try:
        query = "SELECT * FROM Organization ORDER BY created_at DESC LIMIT ? OFFSET ?"
        params = [limit, (page - 1) * limit]
        
        organizations = []
        async with db.execute(query, params) as cursor:
            async for row in cursor:
                organizations.append(Organization(
                    id=row["id"],
                    name=row["name"],
                    data_residency=row["data_residency"],
                    settings=json.loads(row["settings"]) if row["settings"] else None,
                    created_at=row["created_at"]
                ))
        return organizations
    except Exception as e:
        logger.exception(f"Error listing organizations: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error during organization listing")

@router.post("", response_model=Organization, status_code=201)
async def create_organization(
    org_in: OrganizationCreate,
    db: Database = Depends(get_db)
):
    try:
        org_id = str(uuid.uuid4())
        settings_json = json.dumps(org_in.settings) if org_in.settings else None
        
        await db.execute(
            "INSERT INTO Organization (id, name, data_residency, settings) VALUES (?, ?, ?, ?)",
            (org_id, org_in.name, org_in.data_residency.value, settings_json)
        )
        await db.commit()
        
        async with db.execute("SELECT * FROM Organization WHERE id = ?", (org_id,)) as cursor:
            row = await cursor.fetchone()
            
        return Organization(
            id=row["id"],
            name=row["name"],
            data_residency=row["data_residency"],
            settings=json.loads(row["settings"]) if row["settings"] else None,
            created_at=row["created_at"]
        )
    except Exception as e:
        logger.exception(f"Error creating organization: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error during organization creation")

@router.get("/{org_id}", response_model=Organization)
async def get_organization(
    org_id: uuid.UUID,
    db: Database = Depends(get_db)
):
    try:
        async with db.execute("SELECT * FROM Organization WHERE id = ?", (str(org_id),)) as cursor:
            row = await cursor.fetchone()
            
        if not row:
            raise HTTPException(status_code=404, detail="Organization not found")
            
        return Organization(
            id=row["id"],
            name=row["name"],
            data_residency=row["data_residency"],
            settings=json.loads(row["settings"]) if row["settings"] else None,
            created_at=row["created_at"]
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Error getting organization: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error during organization retrieval")

@router.patch("/{org_id}", response_model=Organization)
async def update_organization(
    org_id: uuid.UUID,
    org_update: OrganizationUpdate,
    db: Database = Depends(get_db)
):
    try:
        async with db.execute("SELECT * FROM Organization WHERE id = ?", (str(org_id),)) as cursor:
            existing_org = await cursor.fetchone()
            
        if not existing_org:
            raise HTTPException(status_code=404, detail="Organization not found")
            
        update_data = org_update.model_dump(exclude_unset=True)
        if not update_data:
            return Organization(
                id=existing_org["id"],
                name=existing_org["name"],
                data_residency=existing_org["data_residency"],
                settings=json.loads(existing_org["settings"]) if existing_org["settings"] else None,
                created_at=existing_org["created_at"]
            )
            
        clauses = []
        params = []
        for key, value in update_data.items():
            if key == "settings":
                value = json.dumps(value) if value is not None else None
            elif key == "data_residency" and value is not None:
                value = value.value
                
            clauses.append(f"{key} = ?")
            params.append(value)
            
        params.append(str(org_id))
        query = f"UPDATE Organization SET {', '.join(clauses)} WHERE id = ?"
        
        await db.execute(query, params)
        await db.commit()
        
        async with db.execute("SELECT * FROM Organization WHERE id = ?", (str(org_id),)) as cursor:
            row = await cursor.fetchone()
            
        return Organization(
            id=row["id"],
            name=row["name"],
            data_residency=row["data_residency"],
            settings=json.loads(row["settings"]) if row["settings"] else None,
            created_at=row["created_at"]
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Error updating organization: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error during organization update")
