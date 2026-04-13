# worker.py
from workers import WorkerEntrypoint, Request, Response
from veridevice.main import app  # your existing FastAPI app
import veridevice.core.database as db


# The WorkerEntrypoint Cloudflare will call
class Default(WorkerEntrypoint):
    async def fetch(self, request: Request) -> Response:
        import asgi

        # Store the environment in a global variable so the database module can access it
        db.WORKER_ENV = self.env

        return await asgi.fetch(app, request.js_object, self.env)
