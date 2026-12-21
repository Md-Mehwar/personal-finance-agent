from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import account_tools, agent, analytics, auth, chat, expenses, ledger, planning, reports, stats, transfers
from app.core.body_limit import BodyLimit
from app.core.database import get_db
from app.core.errors import http_error_handler, validation_error_handler


def create_app() -> FastAPI:
    application = FastAPI(
        title="Personal Finance Agent API",
        description="Private income and expense tracking, budgeting, savings, recurring schedules, and reports.",
        version="3.0.0",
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

    @application.get("/api/health", tags=["health"])
    def health(db: Session = Depends(get_db)) -> dict[str, str]:
        try:
            db.execute(text("SELECT 1"))
        except SQLAlchemyError as exc:
            raise HTTPException(status_code=503, detail={"code": "database_unavailable", "message": "Database connection failed."}) from exc
        return {"status": "ok"}

    return application


app = create_app()
