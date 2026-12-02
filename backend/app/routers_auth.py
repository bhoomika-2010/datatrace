from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from .auth import create_token, get_current_user, hash_password, verify_password
from .database import get_db
from .models import User
from .schemas import Token, UserCreate, UserLogin, UserOut
router = APIRouter(prefix="/api/auth", tags=["auth"])

@router.post("/signup", response_model=Token)
def signup(payload: UserCreate, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.email == payload.email)): raise HTTPException(409, "Email already registered")
    user = User(name=payload.name, email=payload.email, password_hash=hash_password(payload.password)); db.add(user); db.commit(); db.refresh(user)
    return Token(access_token=create_token(user.id), user=user)

@router.post("/login", response_model=Token)
def login(payload: UserLogin, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email))
    if not user or not verify_password(payload.password, user.password_hash): raise HTTPException(401, "Invalid email or password")
    return Token(access_token=create_token(user.id), user=user)

@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)): return user
