import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import bcrypt
import jwt
from dotenv import load_dotenv
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field

from app.database import create_user, get_user_by_email, get_user_by_id

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

SECRET_KEY = os.getenv("JWT_SECRET")
if not SECRET_KEY:
    raise RuntimeError("JWT_SECRET is missing. Add it to backend/.env")

ALGORITHM = "HS256"
TOKEN_HOURS = 24

router = APIRouter(prefix="/auth", tags=["auth"])
bearer = HTTPBearer(auto_error=False)   # reads the "Authorization: Bearer <token>" header


# ---------- Passwords ----------

def hash_password(password: str) -> str:
    data = password.encode("utf-8")
    if len(data) > 72:   # bcrypt only looks at the first 72 bytes
        raise ValueError("Password is too long (72 bytes at most).")
    return bcrypt.hashpw(data, bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    data = password.encode("utf-8")
    if len(data) > 72:
        return False
    return bcrypt.checkpw(data, hashed.encode("utf-8"))


# ---------- Tokens ----------

def create_token(user_id: int) -> str:
    payload = {
        "sub": str(user_id),   # "subject": who this token belongs to
        "exp": datetime.now(timezone.utc) + timedelta(hours=TOKEN_HOURS),   # expiry time
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> dict:
    """FastAPI dependency: any endpoint that lists this gets the signed-in user, or a 401."""
    unauthorized = {"WWW-Authenticate": "Bearer"}
    if credentials is None:
        raise HTTPException(status_code=401, detail="Please sign in.", headers=unauthorized)
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, ValueError):
        raise HTTPException(
            status_code=401, detail="Your session has expired. Please sign in again.",
            headers=unauthorized,
        )
    user = get_user_by_id(user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Please sign in again.", headers=unauthorized)
    return user


# ---------- Endpoints ----------

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


def _auth_response(user: dict) -> dict:
    return {"token": create_token(user["id"]), "user": {"id": user["id"], "email": user["email"]}}


@router.post("/register", status_code=201)
def register(body: RegisterRequest):
    email = body.email.lower()
    if get_user_by_email(email):
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    try:
        hashed = hash_password(body.password)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    create_user(email, hashed)
    return _auth_response(get_user_by_email(email))


@router.post("/login")
def login(body: LoginRequest):
    user = get_user_by_email(body.email.lower())
    # Same message for "no such email" and "wrong password", so attackers can't tell which it was
    if user is None or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Incorrect email or password.")
    return _auth_response(user)


@router.get("/me")
def me(user: dict = Depends(get_current_user)):
    return {"id": user["id"], "email": user["email"]}