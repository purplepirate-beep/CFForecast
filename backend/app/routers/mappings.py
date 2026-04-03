from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import verify_upload
from ..schemas import AccountMapping, MappingUpdate, MappingsResponse

router = APIRouter(prefix="/api/v1/uploads", tags=["mappings"])


@router.get("/{upload_id}/mappings", response_model=MappingsResponse)
def get_mappings(
    upload_id: int = Depends(verify_upload),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        text(
            "SELECT am.account_key, c.sub_account, am.report, am.line_item, "
            "am.class, am.sub_class, am.is_customized "
            "FROM account_mappings am "
            "JOIN chart_of_accounts c ON am.upload_id = c.upload_id AND am.account_key = c.account_key "
            "WHERE am.upload_id = :upload_id "
            "ORDER BY am.report, am.class, am.sub_class, am.line_item"
        ),
        {"upload_id": upload_id},
    ).fetchall()

    accounts = [
        AccountMapping(
            account_key=r[0],
            sub_account=r[1] or "",
            report=r[2],
            line_item=r[3],
            class_name=r[4],
            sub_class=r[5],
            is_customized=bool(r[6]),
        )
        for r in rows
    ]

    line_items_rows = db.execute(
        text(
            "SELECT DISTINCT report, line_item FROM account_mappings "
            "WHERE upload_id = :upload_id ORDER BY report, line_item"
        ),
        {"upload_id": upload_id},
    ).fetchall()

    line_items: dict[str, list[str]] = {"BS": [], "PnL": []}
    for r in line_items_rows:
        if r[0] in line_items:
            line_items[r[0]].append(r[1])

    return MappingsResponse(accounts=accounts, line_items=line_items)


@router.put("/{upload_id}/mappings")
def update_mappings(
    updates: list[MappingUpdate],
    upload_id: int = Depends(verify_upload),
    db: Session = Depends(get_db),
):
    for update in updates:
        db.execute(
            text(
                "UPDATE account_mappings SET "
                "report = :report, line_item = :line_item, "
                "class = :class, sub_class = :sub_class, is_customized = 1 "
                "WHERE upload_id = :upload_id AND account_key = :account_key"
            ),
            {
                "upload_id": upload_id,
                "account_key": update.account_key,
                "report": update.report,
                "line_item": update.line_item,
                "class": update.class_name,
                "sub_class": update.sub_class,
            },
        )
    db.commit()
    return {"detail": f"Updated {len(updates)} mappings"}


@router.post("/{upload_id}/mappings/reset")
def reset_mappings(
    upload_id: int = Depends(verify_upload),
    db: Session = Depends(get_db),
):
    db.execute(
        text("DELETE FROM account_mappings WHERE upload_id = :upload_id"),
        {"upload_id": upload_id},
    )
    db.commit()

    rows = db.execute(
        text(
            "SELECT account_key, report, class, sub_class, sub_class2, account "
            "FROM chart_of_accounts WHERE upload_id = :upload_id"
        ),
        {"upload_id": upload_id},
    ).fetchall()

    batch = []
    for r in rows:
        account_key, report, cls, sub_cls, sub_cls2, account = r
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
                "INSERT INTO account_mappings "
                "(upload_id, account_key, report, line_item, class, sub_class, is_customized) "
                "VALUES (:upload_id, :account_key, :report, :line_item, :class, :sub_class, :is_customized)"
            ),
            batch,
        )
    db.commit()
    return {"detail": "Mappings reset to defaults"}
