from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.finance_deps import Account, Store, today
from app.core.config import get_settings
from app.services.rate_limit import limiter
from app.schemas.analytics import PeriodQuery
from app.services.analytics import period_bounds
from app.services.pdf_report import financial_pdf

router = APIRouter(tags=["financial reports"])


@router.get("/reports/pdf", response_class=Response, responses={200: {"content": {"application/pdf": {}}}})
def report_pdf(period: Annotated[PeriodQuery, Query()], user: Account, db: Store):
    limiter.check(f"pdf:{user.id}", get_settings().pdf_max_per_minute, 60)
    reference = today()
    start, end = period_bounds(period, reference)
    content = financial_pdf(db, user.id, start, end, reference)
    return Response(content, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="finance-{start}-to-{end}.pdf"'})
