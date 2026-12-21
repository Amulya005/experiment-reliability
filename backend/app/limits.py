"""Bound uploads before multipart parsing. Never log URLs, filenames or CSV fields."""
import asyncio
import json
import logging
import os
from time import monotonic
from uuid import uuid4

from starlette.responses import JSONResponse

log = logging.getLogger("uvicorn.error")


def limit(key, default):
    value = int(os.getenv(key, default))
    if value < 1:
        raise ValueError(f"{key} must be positive")
    return value


class RequestLimits:
    def __init__(self, app, max_bytes):
        self.app = app
        self.cap = max_bytes + 65536  # allow multipart boundaries
        self.seconds = limit("REQUEST_TIMEOUT_SECONDS", 60)
        self.active = 0
        self.capacity = limit("MAX_CONCURRENT_AUDITS", 2)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request_id = uuid4().hex
        start = monotonic()
        audit = scope["path"] == "/api/audit"
        status = None
        received = 0
        reserved = False

        async def respond(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"].extend([(b"x-request-id", request_id.encode()),
                                           (b"cache-control", b"no-store"),
                                           (b"x-content-type-options", b"nosniff")])
            await send(message)

        async def reject(code, detail):
            await JSONResponse({"detail": detail, "request_id": request_id},
                               status_code=code)(scope, receive, respond)

        async def handle():
            nonlocal received, reserved
            if len(scope["query_string"]) > 8192:
                return await reject(414, "Shorten the analysis settings.")
            if not audit:
                return await self.app(scope, receive, respond)
            if self.active >= self.capacity:
                return await reject(503, "Analysis capacity reached. Retry shortly.")
            self.active += 1
            reserved = True
            length = dict(scope["headers"]).get(b"content-length", b"0")
            if not length.isdigit() or len(length) > 16:
                return await reject(400, "Invalid content length.")
            if int(length) > self.cap:
                return await reject(413, "Request exceeds the upload limit.")
            body = bytearray()
            while True:
                part = await receive()
                if part["type"] == "http.disconnect":
                    return
                chunk = part.get("body", b"")
                received += len(chunk)
                if received > self.cap:
                    return await reject(413, "Request exceeds the upload limit.")
                body.extend(chunk)
                if not part.get("more_body"):
                    break
            delivered = False

            async def buffered():
                nonlocal delivered
                if delivered:
                    return await receive()
                delivered = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}

            await self.app(scope, buffered, respond)

        try:
            await asyncio.wait_for(handle(), timeout=self.seconds)
        except asyncio.TimeoutError:
            if status is None:
                await reject(504, "Analysis timed out. Reduce the dataset or resamples.")
        except Exception:
            if status is not None:
                raise
            await reject(500, "Unexpected service error. Reference the request ID.")
        finally:
            if reserved:
                self.active -= 1
            log.info(json.dumps(dict(event="request", request_id=request_id,
                                     operation="audit" if audit else "other",
                                     status=status, bytes_received=received,
                                     duration_ms=round((monotonic()-start)*1000, 2))))
