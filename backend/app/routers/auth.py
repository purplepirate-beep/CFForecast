from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..auth import create_access_token, hash_password, verify_password
from ..database import get_db
from ..schemas import AuthRequest, AuthResponse

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/register", response_model=AuthResponse)
def register(body: AuthRequest, db: Session = Depends(get_db)):
    existing = db.execute(
        text("SELECT id FROM users WHERE email = :email"),
        {"email": body.email},
    ).fetchone()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    password_hash = hash_password(body.password)
    result = db.execute(
        text("INSERT INTO users (email, password_hash) VALUES (:email, :hash)"),
        {"email": body.email, "hash": password_hash},
    )
    db.commit()
    user_id = result.lastrowid

    token = create_access_token(user_id, body.email)
    return AuthResponse(access_token=token, email=body.email)


@router.post("/login", response_model=AuthResponse)
def login(body: AuthRequest, db: Session = Depends(get_db)):
    row = db.execute(
        text("SELECT id, password_hash FROM users WHERE email = :email"),
        {"email": body.email},
    ).fetchone()
    if not row or not verify_password(body.password, row[1]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    token = create_access_token(row[0], body.email)
    return AuthResponse(access_token=token, email=body.email)
