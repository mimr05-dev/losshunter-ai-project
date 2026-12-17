from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from losshunter.audit import audit
from losshunter.auth import service
from losshunter.auth.deps import get_current_user
from losshunter.auth.security import AuthError
from losshunter.db import get_db
from losshunter.models import User
from losshunter.ratelimit import client_ip, rate_limit
from losshunter.schemas import EmailIn, LoginIn, SignUpIn, TokenIn, UserOut

router = APIRouter(prefix="/api/auth", tags=["auth"])


def user_out(user: User) -> UserOut:
    return UserOut(id=user.id, email=user.email, full_name=user.full_name, role=user.role,
                   lines=user.lines or [], is_verified=user.is_verified, is_active=user.is_active)


@router.post("/signup", dependencies=[Depends(rate_limit("auth"))])
def sign_up(body: SignUpIn, request: Request, db: Session = Depends(get_db)):
    # Registers a supervisor account and sends a verification email
    try:
        message = service.sign_up(db, body.email, body.full_name, body.password, client_ip(request))
    except AuthError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"message": message}


@router.post("/verify", dependencies=[Depends(rate_limit("auth"))])
def verify(body: TokenIn, request: Request, db: Session = Depends(get_db)):
    # Confirms the email address from the link in the verification email
    try:
        user = service.verify_email(db, body.token, client_ip(request))
    except AuthError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"message": "Email verified. You can log in now.", "email": user.email}


@router.post("/resend", dependencies=[Depends(rate_limit("auth"))])
def resend(body: EmailIn, request: Request, db: Session = Depends(get_db)):
    # Sends a new verification link without revealing whether the email exists
    return {"message": service.resend_verification(db, body.email, client_ip(request))}


@router.post("/login", dependencies=[Depends(rate_limit("auth"))])
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    # Returns a signed access token for valid credentials
    try:
        user, token = service.log_in(db, body.email, body.password, client_ip(request))
    except AuthError as exc:
        status = 403 if "Verify" in str(exc) else 401
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    return {"access_token": token, "token_type": "bearer", "user": user_out(user)}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    # Returns the logged-in user
    return user_out(user)


@router.post("/logout")
def logout(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # Records the logout; the frontend deletes its session cookie
    audit(db, "auth.logout", user, ip=client_ip(request))
    return {"message": "Logged out"}
