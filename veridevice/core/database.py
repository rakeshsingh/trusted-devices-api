import requests
import json
import os
import asyncio
import sqlite3
import logging
from typing import Any, List, Optional, Union
from veridevice.core.config import settings
from fastapi import Request

logger = logging.getLogger(__name__)

# Detect if we are running inside a Cloudflare Worker (Pyodide)
IS_WORKER = False
try:
    import js
    IS_WORKER = True
except ImportError:
    pass

# Global variable to store worker environment when running in Cloudflare
WORKER_ENV = None

class D1Response:
    def __init__(self, db: Union['D1Database', 'LocalSQLiteDatabase', 'BindingD1Database'], sql: str, params: Optional[List[Any]] = None):
        self.db = db
        self.sql = sql
        self.params = params or []
        self.results = None
        self._index = 0

    async def _ensure_executed(self):
        if self.results is None:
            if IS_WORKER:
                # In worker (Pyodide), we cannot use run_in_executor (single-threaded)
                # and some DBs (BindingD1Database) are already async.
                if hasattr(self.db, "_query_async"):
                    self.results = await self.db._query_async(self.sql, self.params)
                else:
                    self.results = self.db._query(self.sql, self.params)
            else:
                loop = asyncio.get_event_loop()
                self.results = await loop.run_in_executor(None, self.db._query, self.sql, self.params)
        return self

    def __await__(self):
        return self._ensure_executed().__await__()

    async def fetchone(self) -> Optional[dict]:
        await self._ensure_executed()
        if self.results and self._index < len(self.results):
            res = self.results[self._index]
            self._index += 1
            return res
        return None

    async def fetchall(self) -> List[dict]:
        await self._ensure_executed()
        return self.results or []

    def __aiter__(self):
        return self

    async def __anext__(self):
        await self._ensure_executed()
        if self.results and self._index < len(self.results):
            res = self.results[self._index]
            self._index += 1
            return res
        raise StopAsyncIteration

    async def __aenter__(self):
        await self._ensure_executed()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass

class D1Database:
    """Cloudflare D1 via REST API (for remote access)"""
    def __init__(self, account_id: str, database_id: str, api_token: str):
        self.url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/d1/database/{database_id}/query"
        self.headers = {
            "Authorization": f"Bearer {api_token}",
            "Content-Type": "application/json"
        }
        self.row_factory = None

    def _query(self, sql: str, params: Optional[List[Any]] = None) -> List[dict]:
        payload = {
            "sql": sql,
            "params": params or []
        }
        try:
            response = requests.post(self.url, headers=self.headers, json=payload, timeout=10)
            if response.status_code != 200:
                try:
                    error_data = response.json()
                    raise Exception(f"D1 API error ({response.status_code}): {json.dumps(error_data)}")
                except ValueError:
                    raise Exception(f"D1 API error ({response.status_code}): {response.text}")
            
            data = response.json()
            if not data.get("success"):
                errors = data.get("errors", [])
                raise Exception(f"D1 API error: {json.dumps(errors)}")
            
            result_list = data.get("result", [])
            if not result_list:
                return []
            
            # Return the first result's rows
            return result_list[0].get("results", [])
        except requests.exceptions.RequestException as e:
            if hasattr(e, 'response') and e.response is not None:
                raise Exception(f"D1 Request failed: {str(e)} - {e.response.text}")
            raise Exception(f"D1 Request failed: {str(e)}")

    def execute(self, sql: str, params: Optional[Union[List[Any], tuple]] = None) -> D1Response:
        if isinstance(params, tuple):
            params = list(params)
        return D1Response(self, sql, params)

    async def executescript(self, script: str):
        statements = [s.strip() for s in script.split(";") if s.strip()]
        for statement in statements:
            await self.execute(statement)

    async def commit(self):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass

class BindingD1Database:
    """Cloudflare D1 via native JS bindings (for internal worker access)"""
    def __init__(self, binding: Any):
        self.binding = binding

    async def _query_async(self, sql: str, params: Optional[List[Any]] = None) -> List[dict]:
        from pyodide.ffi import to_js
        
        # Cloudflare D1 binding API: db.prepare(sql).bind(...params).all()
        # executescript style check
        if ";" in sql and not params:
            # D1 supports .exec(sql) for multiple statements
            result = await self.binding.exec(sql)
            # .exec returns no results for queries usually
            return []
        
        stmt = self.binding.prepare(sql)
        if params:
            # Convert python params to JS
            js_params = to_js(params, dict_converter=js.Object.fromEntries)
            stmt = stmt.bind(*js_params)
        
        # .all() returns a promise that resolves to {results: [...], success: bool, ...}
        js_res = await stmt.all()
        
        # Convert JS result back to Python list of dicts
        if js_res and js_res.results:
            return js_res.results.to_py()
        return []

    def execute(self, sql: str, params: Optional[Union[List[Any], tuple]] = None) -> D1Response:
        if isinstance(params, tuple):
            params = list(params)
        return D1Response(self, sql, params)

    async def executescript(self, script: str):
        await self._query_async(script)

    async def commit(self):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass

class LocalSQLiteDatabase:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.row_factory = None

    def _query(self, sql: str, params: Optional[List[Any]] = None) -> List[dict]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            # Fix: only use executescript if there are multiple statements AND no params
            # but also avoid it if it's just a single statement ending in ;
            statements = [s.strip() for s in sql.split(";") if s.strip()]
            
            if len(statements) > 1 and not params:
                conn.executescript(sql)
                rows = []
            else:
                cursor = conn.execute(sql, params or [])
                rows = cursor.fetchall()
            
            result = [dict(row) for row in rows]
            conn.commit()
            return result
        finally:
            conn.close()

    def execute(self, sql: str, params: Optional[Union[List[Any], tuple]] = None) -> D1Response:
        if isinstance(params, tuple):
            params = list(params)
        return D1Response(self, sql, params)

    async def executescript(self, script: str):
        self._query(script)

    async def commit(self):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass

async def get_db(request: Request = None):
    # If running in Worker, try to get D1 binding from ASGI scope (env)
    if IS_WORKER:
        # Check if we have env from global (stored by worker.py)
        global WORKER_ENV
        env = WORKER_ENV
        
        # Check if we have a request with scope if env is not in global
        if not env and request and hasattr(request, "scope"):
            # Log scope keys for debugging
            logger.debug(f"ASGI Scope keys: {list(request.scope.keys())}")
            # Try different common locations for 'env' in ASGI scope
            env = request.scope.get("env") or request.scope.get("cloudflare.env")
            
        if env and hasattr(env, "DB"):
            yield BindingD1Database(env.DB)
            return
        else:
            logger.warning(f"D1 'DB' binding not found in worker. global_env={WORKER_ENV is not None}, request={request is not None}")
    
    # Fallback to REST API if configured
    if settings.cf_account_id and settings.cf_api_token:
        db_id = settings.prod_database_id
        if os.getenv("PYTEST_RUNNING"):
            db_id = settings.test_database_id
        db = D1Database(settings.cf_account_id, db_id, settings.cf_api_token)
        yield db
    else:
        # Fallback to local sqlite
        DB_PATH = settings.database_url.replace("sqlite://", "")
        # Handle absolute paths if necessary
        if not os.path.isabs(DB_PATH) and not DB_PATH.startswith("/"):
             # If running in worker, we might need a specific path or it will be in /
             pass
        
        logger.debug(f"Falling back to LocalSQLiteDatabase with path: {DB_PATH}")
        db = LocalSQLiteDatabase(DB_PATH)
        yield db

async def init_db():
    schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
    with open(schema_path, "r") as f:
        schema = f.read()
    
    async for db in get_db():
        await db.executescript(schema)
        await db.commit()
        break

