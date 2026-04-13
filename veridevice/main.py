from fastapi import FastAPI
from veridevice.api import devices, evaluations, admin, webhooks, organizations
import logging

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(title="Veridevice API", version="0.1.0")

app.include_router(devices.router, prefix="/api/v1/organizations/{org_id}")
app.include_router(devices.admin_router, prefix="/api/v1/organizations/{org_id}")
app.include_router(evaluations.router, prefix="/api/v1/organizations/{org_id}")
app.include_router(admin.router, prefix="/api/v1/organizations/{org_id}")
app.include_router(webhooks.router, prefix="/api/v1/organizations/{org_id}")
app.include_router(organizations.router, prefix="/api/v1")


@app.get("/")
async def root():
    return {"message": "Veridevice Core is running"}
