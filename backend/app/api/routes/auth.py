from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    get_current_user_required,
    hash_password,
    verify_password,
)
from app.models.entities import User
from app.services.local_store import local_create_user, local_get_user_by_email

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=6, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


@router.post("/register")
async def register(payload: RegisterRequest):
    email_norm = payload.email.lower()
    pw_hash = hash_password(payload.password)

    try:
        async with AsyncSessionLocal() as db:
            existing = (
                await db.execute(select(User).where(User.email == email_norm))
            ).scalar_one_or_none()
            if existing:
                raise HTTPException(status_code=400, detail="Email is already registered.")

            user = User(
                email=email_norm,
                full_name=payload.full_name.strip(),
                password_hash=pw_hash,
            )
            db.add(user)
            await db.commit()
            await db.refresh(user)
            token = create_access_token(user.id, user.email)
            refresh = create_refresh_token(user.id, user.email)
            return {
                "access_token": token,
                "refresh_token": refresh,
                "token_type": "bearer",
                "storage": "postgresql",
                "user": {"id": user.id, "email": user.email, "full_name": user.full_name},
            }
    except HTTPException:
        raise
    except Exception:
        # Fallback to persistent SQLite local_users when PostgreSQL is unavailable
        if local_get_user_by_email(email_norm):
            raise HTTPException(status_code=400, detail="Email is already registered.")
        user_dict = local_create_user(email_norm, payload.full_name.strip(), pw_hash)
        token = create_access_token(user_dict["id"], user_dict["email"])
        refresh = create_refresh_token(user_dict["id"], user_dict["email"])
        return {
            "access_token": token,
            "refresh_token": refresh,
            "token_type": "bearer",
            "storage": "sqlite_local",
            "user": user_dict,
        }


@router.post("/login")
async def login(payload: LoginRequest):
    email_norm = payload.email.lower()
    try:
        async with AsyncSessionLocal() as db:
            user = (
                await db.execute(select(User).where(User.email == email_norm))
            ).scalar_one_or_none()
            if not user or not verify_password(payload.password, user.password_hash):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid email or password.",
                )
            token = create_access_token(user.id, user.email)
            refresh = create_refresh_token(user.id, user.email)
            return {
                "access_token": token,
                "refresh_token": refresh,
                "token_type": "bearer",
                "storage": "postgresql",
                "user": {"id": user.id, "email": user.email, "full_name": user.full_name},
            }
    except HTTPException:
        raise
    except Exception:
        local_user = local_get_user_by_email(email_norm)
        if not local_user or not verify_password(payload.password, local_user["password_hash"]):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )
        token = create_access_token(local_user["id"], local_user["email"])
        refresh = create_refresh_token(local_user["id"], local_user["email"])
        return {
            "access_token": token,
            "refresh_token": refresh,
            "token_type": "bearer",
            "storage": "sqlite_local",
            "user": {
                "id": local_user["id"],
                "email": local_user["email"],
                "full_name": local_user["full_name"],
            },
        }


class RefreshRequest(BaseModel):
    refresh_token: str


@router.post("/refresh")
async def refresh_tokens(payload: RefreshRequest):
    data = decode_refresh_token(payload.refresh_token)
    if not data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token.",
        )
    uid = int(data["sub"])
    email = data["email"]
    return {
        "access_token": create_access_token(uid, email),
        "refresh_token": create_refresh_token(uid, email),
        "token_type": "bearer",
    }


@router.post("/logout")
async def logout(current_user: dict = Depends(get_current_user_required)):
    return {"logged_out": True, "user_id": current_user["user_id"]}


@router.get("/me")
async def me(current_user: dict = Depends(get_current_user_required)):
    return current_user
