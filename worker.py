# worker.py
from workers import WorkerEntrypoint, Request, Response
from io import BytesIO
import asyncio
import json
from veridevice.main import app  # your existing FastAPI app


# ASGI bridge
async def handle_asgi(app, request: Request) -> Response:
    url = request.url
    parsed = URL(url)  # Cloudflare URL object

    # Build the ASGI scope
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": request.method.upper(),
        "headers": [
            (k.lower().encode(), v.encode()) for k, v in request.headers.items()
        ],
        "path": parsed.pathname or "/",
        "query_string": (parsed.search or "").lstrip("?").encode(),
        "root_path": "",
        "scheme": parsed.protocol.rstrip(":") if parsed.protocol else "https",
        "server": (parsed.hostname, int(parsed.port or 443)),
    }

    # Read body
    body = await request.bytes()

    # ASGI receive/send callables
    response_started = {}
    response_body = BytesIO()

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message):
        if message["type"] == "http.response.start":
            response_started["status"] = message["status"]
            response_started["headers"] = {
                k.decode(): v.decode() for k, v in message.get("headers", [])
            }
        elif message["type"] == "http.response.body":
            response_body.write(message.get("body", b""))

    await app(scope, receive, send)

    return Response(
        body=response_body.getvalue(),
        status=response_started.get("status", 200),
        headers=response_started.get("headers", {}),
    )


# The WorkerEntrypoint Cloudflare will call
class Default(WorkerEntrypoint):
    async def fetch(self, request: Request) -> Response:
        # return await handle_asgi(app, request)
        import asgi

        return await asgi.fetch(app, request.js_object, self.env)
