from fastapi import Request

from app.core.config import get_settings
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


async def http_error_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
    detail = exc.detail
    if isinstance(detail, dict) and "code" in detail and "message" in detail:
        payload = detail
    else:
        payload = {"code": "request_error", "message": str(detail)}
    return JSONResponse(status_code=exc.status_code, content={"error": payload}, headers=exc.headers)


async def validation_error_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    if get_settings().production:
        return JSONResponse(status_code=422, content={
            "error": {"code": "validation_error", "message": "Check the submitted fields and try again."},
        })
    # Exclude Pydantic's `input` field so request values are never echoed into responses.
    issues = [
        {key: value for key, value in issue.items() if key in {"type", "loc", "msg"}}
        for issue in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "validation_error",
                "message": "The request contains invalid data.",
                "issues": issues,
            }
        },
    )
