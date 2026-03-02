import asyncio
from veridevice.core.database import init_db
import os

if __name__ == "__main__":
    # Ensure we are in the right directory
    os.environ["DATABASE_URL"] = "sqlite:///home/mitthoo/personal/github/trusted-devices-api/db.sqlite3"
    asyncio.run(init_db())
    print("Database initialized.")
