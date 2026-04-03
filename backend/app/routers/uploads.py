import os
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..schemas import QuarterInfo, UploadResponse
from ..services.excel_parser import parse_upload

_BACKEND_DIR = Path(__file__).resolve().parents[2]
UPLOADS_PATH = os.getenv("UPLOADS_PATH", str(_BACKEND_DIR / "uploads"))

router = APIRouter(prefix="/api/v1/uploads", tags=["uploads"])


@router.post("", response_model=UploadResponse)
def upload_file(
    file: UploadFile,
    user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not file.filename or not file.filename.endswith((".xlsx", ".xls")):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Only Excel files (.xlsx, .xls) are supported",
        )

    uploads_dir = Path(UPLOADS_PATH)
    uploads_dir.mkdir(parents=True, exist_ok=True)

    unique_name = f"{uuid.uuid4()}_{file.filename}"
    file_path = uploads_dir / unique_name
    content = file.file.read()
    if len(content) > 50 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="File size exceeds 50MB limit",
        )
    file_path.write_bytes(content)

    result = db.execute(
        text(
            "INSERT INTO uploads (user_id, filename, file_path, status) "
            "VALUES (:user_id, :filename, :file_path, 'pending')"
        ),
        {
            "user_id": user["id"],
            "filename": file.filename,
            "file_path": str(file_path),
        },
    )
    db.commit()
    upload_id = result.lastrowid

    try:
        parse_upload(str(file_path), upload_id, db)
        db.execute(
            text("UPDATE uploads SET status = 'parsed' WHERE id = :id"),
            {"id": upload_id},
        )
        db.commit()
    except Exception as e:
        db.execute(
            text("UPDATE uploads SET status = 'error' WHERE id = :id"),
            {"id": upload_id},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Failed to parse Excel file: {e}",
        )

    row = db.execute(
        text("SELECT id, filename, status, created_at FROM uploads WHERE id = :id"),
        {"id": upload_id},
    ).fetchone()
    return UploadResponse(
        id=row[0], filename=row[1], status=row[2], created_at=row[3]
    )


@router.get("", response_model=list[UploadResponse])
def list_uploads(
    user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        text(
            "SELECT id, filename, status, created_at FROM uploads "
            "WHERE user_id = :user_id ORDER BY created_at DESC"
        ),
        {"user_id": user["id"]},
    ).fetchall()
    return [
        UploadResponse(id=r[0], filename=r[1], status=r[2], created_at=r[3])
        for r in rows
    ]


@router.get("/{upload_id}", response_model=UploadResponse)
def get_upload(
    upload_id: int,
    user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.execute(
        text(
            "SELECT id, filename, status, created_at FROM uploads "
            "WHERE id = :id AND user_id = :user_id"
        ),
        {"id": upload_id, "user_id": user["id"]},
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Upload not found")
    return UploadResponse(id=row[0], filename=row[1], status=row[2], created_at=row[3])


@router.delete("/{upload_id}")
def delete_upload(
    upload_id: int,
    user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.execute(
        text(
            "SELECT id, file_path FROM uploads WHERE id = :id AND user_id = :user_id"
        ),
        {"id": upload_id, "user_id": user["id"]},
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Upload not found")

    for table in [
        "forecast_results",
        "forecast_configs",
        "quarterly_statements",
        "selected_quarters",
        "account_mappings",
        "chart_of_accounts",
        "gl_entries",
    ]:
        db.execute(
            text(f"DELETE FROM {table} WHERE upload_id = :id"),
            {"id": upload_id},
        )
    db.execute(text("DELETE FROM uploads WHERE id = :id"), {"id": upload_id})
    db.commit()

    file_path = Path(row[1])
    if file_path.exists():
        file_path.unlink()

    return {"detail": "Deleted"}


@router.get("/{upload_id}/quarters", response_model=list[QuarterInfo])
def get_quarters(
    upload_id: int,
    user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.execute(
        text("SELECT id FROM uploads WHERE id = :id AND user_id = :user_id"),
        {"id": upload_id, "user_id": user["id"]},
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Upload not found")

    rows = db.execute(
        text(
            "SELECT DISTINCT "
            "CAST(strftime('%Y', date) AS INTEGER) as year, "
            "CAST((CAST(strftime('%m', date) AS INTEGER) - 1) / 3 + 1 AS INTEGER) as quarter "
            "FROM gl_entries WHERE upload_id = :id "
            "ORDER BY year, quarter"
        ),
        {"id": upload_id},
    ).fetchall()
    return [
        QuarterInfo(year=r[0], quarter=r[1], label=f"Q{r[1]} {r[0]}")
        for r in rows
    ]
