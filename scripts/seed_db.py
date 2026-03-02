import asyncio
import sqlite3
import uuid
import os

async def seed_data():
    DB_PATH = "db.sqlite3"
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    org_id = str(uuid.uuid4())
    cursor.execute(
        "INSERT INTO Organization (id, name, data_residency, settings) VALUES (?, ?, ?, ?)",
        (org_id, "Test Org", "US", "{}")
    )
    
    conn.commit()
    conn.close()
    print(f"Seeded organization with ID: {org_id}")
    return org_id

if __name__ == "__main__":
    asyncio.run(seed_data())
