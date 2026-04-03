from fastapi import Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from .auth import get_current_user
from .database import get_db


def verify_upload(
    upload_id: int,
    user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> int:
    row = db.execute(
        text("SELECT id FROM uploads WHERE id = :id AND user_id = :user_id"),
        {"id": upload_id, "user_id": user["id"]},
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Upload not found")
    return upload_id
