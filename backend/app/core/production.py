import hmac
import logging
from ipaddress import ip_address
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import Settings

logger = logging.getLogger("uvicorn.error")


class ProductionSecurity:
    """Only the authenticated Vercel function may supply a visitor address."""

    def __init__(self, app: ASGIApp, settings: Settings):
        self.app = app
        self.settings = settings

    def authorize(self, scope: Scope) -> bool:
        headers = Headers(scope=scope)
        origin = headers.get("origin")
        if origin and origin != self.settings.frontend_origin:
            return False
        if scope["method"] == "GET" and scope["path"] in {"/api/health", "/api/ready"}:
            return True
        if self.settings.health_only:
            return False
        if scope["method"] != "GET" and origin != self.settings.frontend_origin:
            return False
        expected = self.settings.pfa_proxy_secret.get_secret_value()
        if not hmac.compare_digest(headers.get("x-pfa-proxy", "").encode(), expected.encode()):
            return False
        try:
            client = ip_address(headers.get("x-pfa-client-ip", ""))
        except ValueError:
            return False
        scope["client"] = (str(client), 0)
        return True

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = uuid4().hex
        started = False

        async def secured_send(message: Message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
                headers["Cache-Control"] = "private, no-store"
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "no-referrer"
                headers["Strict-Transport-Security"] = "max-age=31536000"
                headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
                if message["status"] >= 500:
                    logger.warning("request_id=%s status=%s", request_id, message["status"])
            await send(message)

        try:
            if not self.authorize(scope):
                response = JSONResponse(
                    {"error": {"code": "forbidden", "message": "Use the configured application to access this service."}},
                    status_code=403,
                )
                await response(scope, receive, secured_send)
                return
            await self.app(scope, receive, secured_send)
        except Exception:
            # Avoid sending exceptions, query strings, cookies or request bodies to the platform logs.
            logger.error("request_id=%s request_failed", request_id)
            if not started:
                response = JSONResponse(
                    {"error": {"code": "internal_error", "message": "The request could not be completed."}},
                    status_code=500,
                )
                await response(scope, receive, secured_send)
