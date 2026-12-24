from collections import defaultdict
from datetime import date
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.finance_deps import reject
from app.core.config import get_settings
from app.models.ledger import Budget
from app.schemas.ledger import LedgerFilters
from app.services.analytics import grouped_transactions, summarize
from app.services.ledger import budget_view, filtered_transactions
from app.services.money import format_rupees

FONT = "PFA-NotoSans"
pdfmetrics.registerFont(TTFont(FONT, str(Path(__file__).resolve().parents[1] / "assets/fonts/NotoSans-Regular.ttf")))
INK = colors.HexColor("#182237")
MUTED = colors.HexColor("#465675")
ACCENT = colors.HexColor("#4945ca")
RULE = colors.HexColor("#d9e0ef")
TITLE = ParagraphStyle("PFA title", fontName=FONT, fontSize=22, leading=28, textColor=INK, spaceAfter=8)
SUBHEAD = ParagraphStyle("PFA section", fontName=FONT, fontSize=13, leading=18, textColor=INK, spaceBefore=15, spaceAfter=6)
TEXT = ParagraphStyle("PFA body", fontName=FONT, fontSize=9, leading=13, textColor=MUTED)


def p(text, style=TEXT):
    return Paragraph(escape(str(text)), style)


def table(headings, rows, widths):
    result = Table([list(headings), *rows], colWidths=widths, repeatRows=1, hAlign="LEFT")
    result.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), FONT), ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("TEXTCOLOR", (0, 0), (-1, -1), INK), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#ececff")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8f9fc")]),
        ("LINEBELOW", (0, 0), (-1, 0), 0.5, RULE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    return result


def category_chart(categories):
    rows = list(categories.items())[:6]
    size = len(rows) * 22 + 8
    chart = Drawing(500, size)
    largest = max(value for _, value in rows)
    for index, (name, amount) in enumerate(rows):
        y = size - 22 * (index + 1)
        chart.add(String(0, y + 3, name, fontName=FONT, fontSize=9, fillColor=MUTED))
        chart.add(Rect(128, y + 1, 230 * amount / largest, 11, fillColor=ACCENT, strokeColor=None))
        chart.add(String(369, y + 3, format_rupees(amount), fontName=FONT, fontSize=9, fillColor=INK))
    return chart


def period_budgets(db: Session, user_id: str, start: date, end: date):
    limit = get_settings().pdf_max_budget_rows
    rows = db.scalars(select(Budget).where(Budget.user_id == user_id, Budget.month >= start.isoformat()[:7],
                                           Budget.month <= end.isoformat()[:7]).order_by(Budget.month, Budget.category).limit(limit + 1)).all()
    if len(rows) > limit:
        reject(422, "report_too_large", "Select a shorter period to include all budgets in the report.")
    if not rows:
        return []
    by_month = defaultdict(lambda: defaultdict(int))
    for day, kind, category, amount, _ in grouped_transactions(db, user_id, start, end):
        if kind == "expense":
            by_month[day.isoformat()[:7]][category] += int(amount)
    return [budget_view(budget, by_month[budget.month], sum(by_month[budget.month].values())) for budget in rows]


def financial_pdf(db: Session, user_id: str, start: date, end: date, generated: date) -> bytes:
    summary = summarize(db, user_id, start, end)
    budgets = period_budgets(db, user_id, start, end)
    rows = db.execute(filtered_transactions(user_id, LedgerFilters(start=start, end=end)).limit(get_settings().pdf_max_rows)).mappings().all()
    stream = BytesIO()
    document = SimpleDocTemplate(stream, pagesize=A4, leftMargin=42, rightMargin=42, topMargin=42, bottomMargin=42,
                                 title="Personal Finance Agent — Financial report", author="Personal Finance Agent")
    rate = "Unavailable (no income)" if summary.savings_rate is None else f"{summary.savings_rate:g}%"
    story = [p("Financial report", TITLE), p(f"Reporting period: {start} through {end}"),
             p(f"Generated: {generated} · Currency: INR"), Spacer(1, 13),
             table(("Financial summary", "Amount"), [
                 ("Total income", format_rupees(summary.income_paise)), ("Total expenses", format_rupees(summary.expense_paise)),
                 ("Net savings", format_rupees(summary.net_savings_paise)), ("Savings rate", rate),
                 ("Transaction count", str(summary.transaction_count)),
             ], (260, 245))]
    story.append(p("Category expenditure", SUBHEAD))
    if summary.category_totals:
        story.append(category_chart(summary.category_totals))
        story.append(table(("Category", "Spent"), [(p(name), format_rupees(value)) for name, value in summary.category_totals.items()], (260, 245)))
    else:
        story.append(p("No expenses recorded for this period."))
    story.append(p("Budget performance", SUBHEAD))
    if budgets:
        story.append(p("Spending shown is limited to the reporting period. Overall and category allocations are separate."))
        story.append(table(("Month / category", "Allocated", "Spent", "Usage"), [
            (p(f"{budget.month} · {budget.category}"), format_rupees(budget.amount_paise),
             format_rupees(budget.spent_paise), f"{budget.used_percent:g}%")
            for budget in budgets
        ], (185, 115, 115, 90)))
    else:
        story.append(p("No budgets set for this period."))
    story.append(p("Transaction summary", SUBHEAD))
    if rows:
        story.append(p(f"Newest {len(rows)} of {summary.transaction_count} transactions in the reporting period."))
        story.append(table(("Date", "Description", "Type / category", "Amount"), [
            (row["date"].isoformat(), p(row["description"]), p(f"{row['kind'].title()} · {row['category']}"),
             format_rupees(-row["amount_paise"] if row["kind"] == "expense" else row["amount_paise"])) for row in rows
        ], (84, 174, 132, 115)))
    else:
        story.append(p("No transactions recorded for this period."))

    def footer(canvas, doc):
        canvas.setStrokeColor(RULE)
        canvas.line(42, 34, 553, 34)
        canvas.setFont(FONT, 8)
        canvas.setFillColor(MUTED)
        canvas.drawString(42, 22, "Personal Finance Agent")
        canvas.drawRightString(553, 22, f"Page {doc.page}")

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return stream.getvalue()
