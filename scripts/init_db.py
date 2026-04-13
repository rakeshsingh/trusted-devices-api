import asyncio
from veridevice.core.database import init_db
import os

if __name__ == "__main__":
    # Ensure we are in the right directory
    os.environ["DATABASE_URL"] = f"sqlite://{os.path.join(os.getcwd(), 'db.sqlite3')}"
    asyncio.run(init_db())
    print("Database initialized.")
