import csv
from datetime import date
from hashlib import sha256
from io import StringIO

from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.finance_deps import reject
from app.core.security import utc_now
from app.models.account_tools import ImportBatch
from app.models.expense import Expense
from app.models.ledger import Income
from app.models.user import User
from app.schemas.expense import ExpenseCreate
from app.schemas.ledger import IncomeInput, Input, Transaction
from app.services.ledger import transaction_rows
from app.services.money import rupees_to_paise
from app.services.records import insert_for

HEADER = ("description", "type", "category", "amount", "date")


class PreviewItem(Input):
    line: int
    transaction: Transaction | None = None
    issue: str | None = None
    duplicate: bool = False


class Preview(Input):
    batch_id: str | None
    rows: list[PreviewItem]
    duplicate_count: int
    invalid_count: int
    ready_count: int


class ImportResult(Input):
    imported: int
    skipped: int


def safe_cell(text: str) -> str:
    if text.startswith(("\t", "\n", "\r")) or text.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")):
        return "'" + text
    return text


def decimal_text(paise: int) -> str:
    rupees, remainder = divmod(paise, 100)
    return f"{rupees}.{remainder:02d}"


def encode_csv(rows):
    line = StringIO(newline="")
    writer = csv.writer(line)
    writer.writerow(HEADER)
    yield "\ufeff" + line.getvalue()
    for row in rows:
        line.seek(0)
        line.truncate()
        writer.writerow((safe_cell(row["description"]), row["kind"], safe_cell(row["category"]),
                         decimal_text(row["amount_paise"]), row["date"].isoformat()))
        yield line.getvalue()


def fingerprint(row) -> tuple:
    return row.kind, row.description, row.category, row.amount_paise, row.date


def parse_csv(data: bytes, row_limit: int, reference: date) -> list[PreviewItem]:
    try:
        reader = csv.reader(StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
        if tuple(cell.strip().lower() for cell in next(reader, [])) != HEADER:
            reject(422, "csv_headers", "Use the columns description, type, category, amount, date in that order.")
        output = []
        for cells in reader:
            if not cells or not any(cell.strip() for cell in cells):
                continue
            if len(output) >= row_limit:
                reject(413, "csv_too_many_rows", f"A CSV can contain up to {row_limit} transactions.")
            line = reader.line_num
            if len(cells) != len(HEADER):
                output.append(PreviewItem(line=line, issue="Expected five columns."))
                continue
            description, kind, category, amount, day = (cell.strip() for cell in cells)
            try:
                if kind == "income":
                    parsed = IncomeInput(description=description, amount=amount, category=category, income_date=day)
                    date_value = parsed.income_date
                elif kind == "expense":
                    parsed = ExpenseCreate(description=description, amount=amount, category=category, expense_date=day)
                    date_value = parsed.expense_date
                else:
                    output.append(PreviewItem(line=line, issue="Type must be income or expense."))
                    continue
                if date_value > reference:
                    output.append(PreviewItem(line=line, issue="Date cannot be in the future."))
                    continue
                transaction = Transaction(id=f"csv-{line}", kind=kind, description=parsed.description,
                                          amount_paise=rupees_to_paise(parsed.amount), date=date_value,
                                          category=str(parsed.category), notes=None)
                output.append(PreviewItem(line=line, transaction=transaction))
            except ValidationError as failure:
                details = "; ".join(f"{error['loc'][0]}: {error['msg']}" for error in failure.errors(include_input=False))
                output.append(PreviewItem(line=line, issue=details))
    except (UnicodeError, csv.Error):
        reject(422, "malformed_csv", "Choose a valid UTF-8 CSV file.")
    if not output:
        reject(422, "empty_csv", "The CSV does not contain transactions.")
    return output


def flag_duplicates(db: Session, user_id: str, rows: list[PreviewItem]) -> None:
    items = [row.transaction for row in rows if row.transaction]
    if not items:
        return
    dates = [item.date for item in items]
    names = {item.description for item in items}
    ledger = transaction_rows(user_id, min(dates), max(dates))
    found = db.execute(select(ledger).where(ledger.c.description.in_(names))).all()
    fingerprints = {fingerprint(row) for row in found}
    for row in rows:
        if row.transaction:
            identity = fingerprint(row.transaction)
            row.duplicate = identity in fingerprints
            fingerprints.add(identity)


def preview_csv(db: Session, user_id: str, data: bytes, row_limit: int, reference: date) -> Preview:
    rows = parse_csv(data, row_limit, reference)
    flag_duplicates(db, user_id, rows)
    invalid = sum(row.issue is not None for row in rows)
    duplicates = sum(row.duplicate for row in rows)
    batch_id = None
    if not invalid:
        digest = sha256(data).hexdigest()
        db.execute(insert_for(db, ImportBatch).values(user_id=user_id, digest=digest)
                   .on_conflict_do_nothing(index_elements=["user_id", "digest"]))
        batch = db.scalar(select(ImportBatch).where(ImportBatch.user_id == user_id, ImportBatch.digest == digest))
        batch_id = batch.id
        db.commit()
    return Preview(batch_id=batch_id, rows=rows, duplicate_count=duplicates, invalid_count=invalid,
                   ready_count=len(rows) - invalid - duplicates)


def confirm_import(db: Session, user_id: str, batch_id: str, data: bytes, row_limit: int, reference: date) -> ImportResult:
    digest = sha256(data).hexdigest()
    # Acquire the same account's write lock before re-checking hashes and duplicate rows.
    db.execute(update(User).where(User.id == user_id).values(name=User.name).execution_options(synchronize_session=False))
    batch = db.scalar(select(ImportBatch).where(ImportBatch.id == batch_id, ImportBatch.user_id == user_id))
    if batch is None:
        reject(404, "preview_missing", "Preview the file before importing it.")
    if batch.digest != digest:
        reject(409, "preview_changed", "The selected file changed. Preview it again.")
    if batch.imported_count is not None:
        return ImportResult(imported=batch.imported_count, skipped=batch.skipped_count or 0)
    rows = parse_csv(data, row_limit, reference)
    if any(row.issue for row in rows):
        reject(422, "invalid_rows", "Correct the CSV rows and preview again before importing.")
    flag_duplicates(db, user_id, rows)
    saved = 0
    for row in rows:
        tx = row.transaction
        if tx is None or row.duplicate:
            continue
        payload = dict(user_id=user_id, description=tx.description, amount_paise=tx.amount_paise, category=tx.category)
        entry = Expense(**payload, expense_date=tx.date, created_at=utc_now()) if tx.kind == "expense" else Income(**payload, income_date=tx.date)
        db.add(entry)
        saved += 1
    batch.imported_count = saved
    batch.skipped_count = len(rows) - saved
    db.commit()
    return ImportResult(imported=saved, skipped=len(rows) - saved)
