import aiosqlite
import os
import logging
import asyncio
from typing import Any, List, Optional, Union
from veridevice.core.config import settings
from fastapi import Request

logger = logging.getLogger(__name__)

class Database:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._connection: Optional[aiosqlite.Connection] = None

    async def connect(self):
        if not self._connection:
            self._connection = await aiosqlite.connect(self.db_path)
            self._connection.row_factory = aiosqlite.Row

    async def disconnect(self):
        if self._connection:
            await self._connection.close()
            self._connection = None

    def execute(self, sql: str, params: Optional[Union[List[Any], tuple]] = None):
        return ExecuteContextManager(self, sql, params)

    async def executescript(self, script: str):
        await self.connect()
        await self._connection.executescript(script)

    async def commit(self):
        if self._connection:
            await self._connection.commit()

    async def __aenter__(self):
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.disconnect()

class ExecuteContextManager:
    def __init__(self, db: Database, sql: str, params: Optional[Union[List[Any], tuple]] = None):
        self.db = db
        self.sql = sql
        self.params = params
        self.cursor: Optional[aiosqlite.Cursor] = None

    async def _execute(self):
        await self.db.connect()
        return await self.db._connection.execute(self.sql, self.params or [])

    def __await__(self):
        return self._execute().__await__()

    async def __aenter__(self):
        self.cursor = await self._execute()
        return self.cursor

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.cursor:
            await self.cursor.close()

async def get_db(request: Request = None):
    # Get DB path from settings
    DB_PATH = settings.database_url.replace("sqlite://", "")
    
    # Handle pytest environment
    if os.getenv("PYTEST_RUNNING"):
        DB_PATH = "test_db.sqlite3"
        
    async with Database(DB_PATH) as db:
        yield db

async def init_db():
    schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
    with open(schema_path, "r") as f:
        schema = f.read()
    
    async for db in get_db():
        await db.executescript(schema)
        await db.commit()
        break
