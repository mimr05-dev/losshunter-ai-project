from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from losshunter.auth.security import AuthError, decode_access_token
from losshunter.db import get_db
from losshunter.factory import load_factory
from losshunter.models import User


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    # Reads the Bearer token, checks it and loads the user
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Not logged in")
    try:
        payload = decode_access_token(header[7:].strip())
    except AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    user = db.get(User, int(payload["sub"]))
    if user is None or not user.is_active or not user.is_verified:
        raise HTTPException(status_code=401, detail="Account not available")
    if payload.get("role") != user.role:
        raise HTTPException(status_code=401, detail="Your role changed. Log in again.")
    return user


def require_role(*roles: str):
    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="You do not have permission for this")
        return user
    return dependency


def allowed_lines(user: User) -> list[str]:
    # Managers and admins see every line; supervisors see their assigned lines
    codes = [line.code for line in load_factory().lines]
    if user.role in ("manager", "admin"):
        return codes
    return [code for code in (user.lines or []) if code in codes]


def check_line_access(user: User, line_code: str) -> None:
    if line_code not in allowed_lines(user):
        raise HTTPException(status_code=404, detail="Not found")
