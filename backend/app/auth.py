from datetime import datetime, timedelta, timezone
import hashlib
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.orm import Session
from .config import get_settings
from .database import get_db
from .models import APIKey, User

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
bearer = HTTPBearer(auto_error=False)

def hash_password(value: str) -> str: return pwd_context.hash(value)
def verify_password(value: str, hashed: str) -> bool: return pwd_context.verify(value, hashed)
def create_token(user_id: int) -> str:
    settings = get_settings()
    return jwt.encode({"sub": str(user_id), "exp": datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)}, settings.jwt_secret, algorithm="HS256")

def get_current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), x_api_key: str | None = Header(default=None), db: Session = Depends(get_db)) -> User:
    if x_api_key:
        api_key = db.scalar(select(APIKey).where(APIKey.key_hash == hashlib.sha256(x_api_key.encode()).hexdigest(), APIKey.revoked_at.is_(None)))
        if api_key:
            return api_key.project.user
    if not credentials: raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    try:
        payload = jwt.decode(credentials.credentials, get_settings().jwt_secret, algorithms=["HS256"])
        user_id = int(payload.get("sub", ""))
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid authentication token")
    user = db.get(User, user_id)
    if not user: raise HTTPException(status_code=401, detail="User not found")
    return user

def get_project_api_key(value: str, db: Session) -> APIKey:
    key = db.scalar(select(APIKey).where(APIKey.key_hash == hash_password(value)))
    if key is None:
        for candidate in db.scalars(select(APIKey).where(APIKey.revoked_at.is_(None))):
            if verify_password(value, candidate.key_hash): return candidate
    if key is None: raise HTTPException(status_code=401, detail="Invalid project API key")
    return key
