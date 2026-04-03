import openpyxl
from sqlalchemy import text
from sqlalchemy.orm import Session


def parse_upload(file_path: str, upload_id: int, db: Session):
    wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)

    try:
        _parse_chart_of_accounts(wb, upload_id, db)
        _parse_gl_entries(wb, upload_id, db)
        _create_default_mappings(upload_id, db)
    finally:
        wb.close()


def _parse_chart_of_accounts(wb: openpyxl.Workbook, upload_id: int, db: Session):
    ws = wb["Chart of Accounts"]
    rows = list(ws.iter_rows(min_row=2, values_only=True))

    batch = []
    for row in rows:
        if not row[0]:
            continue
        account_key = int(row[0])
        report = "BS" if row[1] == "Balance Sheet" else "PnL"
        batch.append(
            {
                "upload_id": upload_id,
                "account_key": account_key,
                "report": report,
                "class": row[2],
                "sub_class": row[3],
                "sub_class2": row[4],
                "account": row[5],
                "sub_account": row[6],
            }
        )

    if batch:
        db.execute(
            text(
                "INSERT INTO chart_of_accounts "
                "(upload_id, account_key, report, class, sub_class, sub_class2, account, sub_account) "
                "VALUES (:upload_id, :account_key, :report, :class, :sub_class, :sub_class2, :account, :sub_account)"
            ),
            batch,
        )
        db.commit()


def _parse_gl_entries(wb: openpyxl.Workbook, upload_id: int, db: Session):
    ws = wb["GL"]
    batch = []
    batch_size = 1000

    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row[1]:
            continue

        entry_no = str(row[0]) if row[0] else None
        date = row[1]
        if hasattr(date, "strftime"):
            date_str = date.strftime("%Y-%m-%d")
        else:
            date_str = str(date)

        territory_key = row[2]
        if isinstance(territory_key, str) and territory_key.startswith("="):
            territory_key = None
        elif territory_key is not None:
            try:
                territory_key = int(territory_key)
            except (ValueError, TypeError):
                territory_key = None

        account_key = row[3]
        if isinstance(account_key, str) and account_key.startswith("="):
            continue
        try:
            account_key = int(account_key)
        except (ValueError, TypeError):
            continue

        amount = row[5]
        if amount is None:
            continue
        try:
            amount = float(amount)
        except (ValueError, TypeError):
            continue

        batch.append(
            {
                "upload_id": upload_id,
                "entry_no": entry_no,
                "date": date_str,
                "territory_key": territory_key,
                "account_key": account_key,
                "details": row[4],
                "amount": amount,
            }
        )

        if len(batch) >= batch_size:
            _insert_gl_batch(db, batch)
            batch = []

    if batch:
        _insert_gl_batch(db, batch)


def _insert_gl_batch(db: Session, batch: list[dict]):
    db.execute(
        text(
            "INSERT INTO gl_entries "
            "(upload_id, entry_no, date, territory_key, account_key, details, amount) "
            "VALUES (:upload_id, :entry_no, :date, :territory_key, :account_key, :details, :amount)"
        ),
        batch,
    )
    db.commit()


def _create_default_mappings(upload_id: int, db: Session):
    rows = db.execute(
        text(
            "SELECT account_key, report, class, sub_class, sub_class2, account, sub_account "
            "FROM chart_of_accounts WHERE upload_id = :upload_id"
        ),
        {"upload_id": upload_id},
    ).fetchall()

    batch = []
    for r in rows:
        account_key, report, cls, sub_cls, sub_cls2, account, sub_account = r
        line_item = f"{sub_cls2} > {account}" if sub_cls2 else account
        batch.append(
            {
                "upload_id": upload_id,
                "account_key": account_key,
                "report": report,
                "line_item": line_item,
                "class": cls,
                "sub_class": sub_cls,
                "is_customized": 0,
            }
        )

    if batch:
        db.execute(
            text(
                "INSERT OR REPLACE INTO account_mappings "
                "(upload_id, account_key, report, line_item, class, sub_class, is_customized) "
                "VALUES (:upload_id, :account_key, :report, :line_item, :class, :sub_class, :is_customized)"
            ),
            batch,
        )
        db.commit()
