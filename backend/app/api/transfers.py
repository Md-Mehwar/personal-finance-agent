from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import StreamingResponse

from app.api.finance_deps import Account, CSRF, Store, reject, today
from app.core.config import get_settings
from app.schemas.ledger import LedgerFilters, Month
from app.services.csv_transfer import ImportResult, Preview, confirm_import, encode_csv, preview_csv
from app.services.ledger import filtered_transactions
from app.services.monthly import parse_month

router = APIRouter(tags=["CSV transfers"])


class ExportFilters(LedgerFilters):
    month: Month | None = None


async def read_csv(request: Request) -> bytes:
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "text/csv":
        reject(415, "csv_content_type", "Upload a CSV file.")
    limit = get_settings().csv_max_bytes
    length = request.headers.get("content-length", "")
    if length.isdecimal() and (len(length) > 10 or int(length) > limit):
        reject(413, "csv_too_large", "The CSV file exceeds the upload limit.")
    payload = bytearray()
    async for chunk in request.stream():
        if len(payload) + len(chunk) > limit:
            reject(413, "csv_too_large", "The CSV file exceeds the upload limit.")
        payload.extend(chunk)
    return bytes(payload)


Upload = Annotated[bytes, Depends(read_csv)]
CSV_DOWNLOAD = {200: {"content": {"text/csv": {"schema": {"type": "string"}}}}}
CSV_UPLOAD = {"requestBody": {"required": True, "content": {"text/csv": {"schema": {"type": "string", "format": "binary"}}}}}


def csv_download(rows, filename):
    headers = {"Content-Disposition": f'attachment; filename="{filename}"'}
    settings = get_settings()
    if not settings.serverless:
        return StreamingResponse(encode_csv(rows), media_type="text/csv", headers=headers)
    # Check the final UTF-8 size before sending headers so a large export never looks complete.
    content = bytearray()
    for line in encode_csv(rows):
        content.extend(line.encode("utf-8"))
        if len(content) > settings.download_max_bytes:
            reject(413, "export_too_large", "Choose a shorter period or a transaction type for this export.")
    return Response(bytes(content), media_type="text/csv", headers=headers)


@router.get("/transactions/export", response_class=StreamingResponse, responses=CSV_DOWNLOAD)
def export_transactions(filters: Annotated[ExportFilters, Query()], user: Account, db: Store):
    if filters.month:
        start, end = parse_month(filters.month)
        filters = filters.model_copy(update={"start": start, "end": end})
    rows = db.execute(filtered_transactions(user.id, filters).execution_options(yield_per=500)).mappings()
    return csv_download(rows, "transactions.csv")


@router.get("/transactions/import/template", response_class=StreamingResponse, responses=CSV_DOWNLOAD)
def import_template(_user: Account):
    return csv_download([
        {"description": "Example salary", "kind": "income", "category": "Salary", "amount_paise": 4000000,
         "date": date(2024, 11, 1)},
        {"description": "Example groceries", "kind": "expense", "category": "Groceries", "amount_paise": 12550,
         "date": date(2024, 11, 2)},
    ], "transaction-template.csv")


@router.post("/transactions/import/preview", response_model=Preview, openapi_extra=CSV_UPLOAD)
def preview(user: Account, db: Store, _csrf: CSRF, raw: Upload):
    return preview_csv(db, user.id, raw, get_settings().csv_max_rows, today())


@router.post("/transactions/import/{batch_id}/confirm", response_model=ImportResult, openapi_extra=CSV_UPLOAD)
def confirm(batch_id: str, user: Account, db: Store, _csrf: CSRF, raw: Upload):
    return confirm_import(db, user.id, batch_id, raw, get_settings().csv_max_rows, today())
