import json
import time
import uuid
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

import logging

logger = logging.getLogger("knowledgeos.request")


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = str(uuid.uuid4())
        start = time.monotonic()
        response = await call_next(request)
        duration_ms = int((time.monotonic() - start) * 1000)
        segments = [segment for segment in request.url.path.strip("/").split("/") if segment]
        workspace_id = segments[1] if len(segments) > 1 and segments[0] == "workspaces" else None
        log_entry: dict[str, Any] = {
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code,
            "duration_ms": duration_ms,
        }
        if workspace_id:
            log_entry["workspace_id"] = workspace_id
        logger.info(json.dumps(log_entry))
        response.headers["X-Request-Id"] = request_id
        return response
