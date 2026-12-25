from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api import account_tools, agent, analytics, auth, chat, expenses, ledger, planning, reports, stats, transfers
from app.core.body_limit import BodyLimit
from app.core.config import get_settings
from app.core.production import ProductionSecurity
from app.core.database import get_db
from app.core.errors import http_error_handler, validation_error_handler


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        openapi_url=None if settings.production else "/openapi.json",
        redirect_slashes=not settings.production,
        title="Personal Finance Agent API",
        description="Private income and expense tracking, budgeting, savings, recurring schedules, and reports.",
        version="4.1.0",
    )
    application.add_exception_handler(StarletteHTTPException, http_error_handler)
    application.add_exception_handler(RequestValidationError, validation_error_handler)
    application.include_router(auth.router, prefix="/api")
    application.include_router(expenses.router, prefix="/api")
    application.include_router(ledger.router, prefix="/api")
    application.include_router(planning.router, prefix="/api")
    application.include_router(analytics.router, prefix="/api")
    application.include_router(account_tools.router, prefix="/api")
    application.include_router(transfers.router, prefix="/api")
    application.include_router(reports.router, prefix="/api")
    application.add_middleware(BodyLimit)
    application.include_router(stats.router, prefix="/api")
    application.include_router(chat.router, prefix="/api")
    application.include_router(agent.router, prefix="/api")

    @application.exception_handler(SQLAlchemyError)
    async def database_failure(_request: Request, _exc: SQLAlchemyError) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={"error": {"code": "database_unavailable", "message": "The database could not complete this request."}},
        )

    @application.middleware("http")
    async def prevent_api_caching(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
            response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    if settings.production:
        application.add_middleware(ProductionSecurity, settings=settings)
        application.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts, www_redirect=False)

        @application.get("/api/health", tags=["health"])
        def liveness() -> dict[str, str]:
            # Render probes frequently. A liveness probe should let idle Neon compute suspend.
            return {"status": "ok"}

    @application.get("/api/ready" if settings.production else "/api/health", tags=["health"])
    def health(db: Session = Depends(get_db)) -> dict[str, str]:
        try:
            db.execute(text("SELECT 1"))
            if settings.production:
                revision = db.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
                if revision != "0008":
                    raise HTTPException(503, detail={"code": "schema_outdated", "message": "Database migration required."})
                return {"status": "ok", "revision": revision} if settings.serverless else {"status": "ok"}
        except SQLAlchemyError as exc:
            raise HTTPException(status_code=503, detail={"code": "database_unavailable", "message": "Database connection failed."}) from exc
        return {"status": "ok"}

    return application


app = create_app()
