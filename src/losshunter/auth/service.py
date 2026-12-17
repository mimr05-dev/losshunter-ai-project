from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from losshunter.audit import audit
from losshunter.auth.security import (
    DUMMY_HASH,
    AuthError,
    check_password_strength,
    create_access_token,
    hash_password,
    hash_token,
    new_email_token,
    normalise_email,
    verify_password,
)
from losshunter.config import settings
from losshunter.factory import load_factory
from losshunter.models import EmailToken, User
from losshunter.notify.email import send_email

ROLES = ("supervisor", "manager", "admin")
SIGNUP_MESSAGE = "Check your inbox for a link to verify your email address."


def _check_lines(lines: list[str]) -> list[str]:
    if not lines:
        return []
    valid = {line.code for line in load_factory().lines}
    unknown = [code for code in lines if code not in valid]
    if unknown:
        raise AuthError(f"Unknown line codes: {', '.join(unknown)}")
    return sorted(set(lines))


def create_user_direct(db: Session, email: str, full_name: str, password: str, role: str,
                       lines: list[str]) -> User:
    # Creates an already-verified user; used by admins and the command line
    if role not in ROLES:
        raise AuthError(f"Role must be one of {', '.join(ROLES)}")
    email = normalise_email(email, block_disposable=False)
    check_password_strength(password, email)
    if db.scalar(select(User).where(User.email == email)):
        raise AuthError("A user with this email already exists")
    user = User(email=email, full_name=full_name.strip()[:120] or email, password_hash=hash_password(password),
                role=role, lines=_check_lines(lines), is_verified=True)
    db.add(user)
    db.flush()
    audit(db, "user.created", user, target=f"user:{user.id}", detail={"role": role, "lines": user.lines,
                                                                       "via": "admin"}, commit=False)
    db.commit()
    return user


def sign_up(db: Session, email: str, full_name: str, password: str, ip: str | None) -> str:
    # Registers a supervisor account and emails a verification link
    email = normalise_email(email)
    check_password_strength(password, email)
    name = full_name.strip()
    if not name or len(name) > 120:
        raise AuthError("Full name must be 1 to 120 characters")
    existing = db.scalar(select(User).where(User.email == email))
    if existing:
        audit(db, "auth.signup_existing", existing, ip=ip)
        return SIGNUP_MESSAGE
    user = User(email=email, full_name=name, password_hash=hash_password(password), role="supervisor",
                lines=[], is_verified=False)
    db.add(user)
    db.flush()
    _send_verification(db, user)
    audit(db, "auth.signup", user, target=f"user:{user.id}", ip=ip, commit=False)
    db.commit()
    return SIGNUP_MESSAGE


def _send_verification(db: Session, user: User) -> None:
    token, token_hash = new_email_token()
    db.add(EmailToken(user_id=user.id, token_hash=token_hash, purpose="verify",
                      expires_at=datetime.now(timezone.utc) + timedelta(hours=settings.verify_token_hours)))
    link = f"{settings.frontend_url.rstrip('/')}/verify?token={token}"
    send_email(
        user.email,
        "Verify your LossHunter AI account",
        f"Hello {user.full_name},\n\nOpen this link to verify your email address:\n{link}\n\n"
        f"The link expires in {settings.verify_token_hours} hours. If you did not sign up, ignore this email.",
    )


def resend_verification(db: Session, email: str, ip: str | None) -> str:
    try:
        email = normalise_email(email, block_disposable=False)
    except AuthError:
        return SIGNUP_MESSAGE
    user = db.scalar(select(User).where(User.email == email))
    if user and not user.is_verified:
        _send_verification(db, user)
        audit(db, "auth.resend_verification", user, ip=ip, commit=False)
        db.commit()
    return SIGNUP_MESSAGE


def verify_email(db: Session, token: str, ip: str | None) -> User:
    # Marks the account verified if the token is valid, unused and not expired
    record = db.scalar(select(EmailToken).where(EmailToken.token_hash == hash_token(token),
                                                EmailToken.purpose == "verify"))
    now = datetime.now(timezone.utc)
    if record is None or record.used_at is not None or record.expires_at < now:
        raise AuthError("This verification link is invalid or has expired")
    user = db.get(User, record.user_id)
    record.used_at = now
    user.is_verified = True
    audit(db, "auth.verified", user, target=f"user:{user.id}", ip=ip, commit=False)
    db.commit()
    return user


def log_in(db: Session, email: str, password: str, ip: str | None) -> tuple[User, str]:
    # Checks the password, locks the account after repeated failures, and issues a token
    try:
        email = normalise_email(email, block_disposable=False)
    except AuthError:
        verify_password(password, DUMMY_HASH)
        raise AuthError("Email or password is incorrect")
    user = db.scalar(select(User).where(User.email == email))
    now = datetime.now(timezone.utc)
    if user is None:
        verify_password(password, DUMMY_HASH)
        audit(db, "auth.login_failed", email=email, ip=ip, detail={"reason": "unknown email"})
        raise AuthError("Email or password is incorrect")
    if user.locked_until and user.locked_until > now:
        audit(db, "auth.login_locked", user, ip=ip)
        raise AuthError("Too many failed attempts. Try again later.")
    if not verify_password(password, user.password_hash):
        user.failed_logins += 1
        detail = {"failures": user.failed_logins}
        if user.failed_logins >= settings.login_max_failures:
            user.locked_until = now + timedelta(minutes=settings.login_lockout_minutes)
            user.failed_logins = 0
            detail["locked_until"] = user.locked_until.isoformat()
        audit(db, "auth.login_failed", user, ip=ip, detail=detail, commit=False)
        db.commit()
        raise AuthError("Email or password is incorrect")
    if not user.is_active:
        raise AuthError("This account has been disabled")
    if not user.is_verified:
        raise AuthError("Verify your email address before logging in")
    user.failed_logins = 0
    user.locked_until = None
    user.last_login = now
    audit(db, "auth.login", user, ip=ip, commit=False)
    db.commit()
    return user, create_access_token(user.id, user.role)


def update_user(db: Session, admin: User, user: User, role: str | None, lines: list[str] | None,
                is_active: bool | None, ip: str | None) -> User:
    # Admin change to a user's role, lines or active flag
    before = {"role": user.role, "lines": user.lines, "is_active": user.is_active}
    if role is not None:
        if role not in ROLES:
            raise AuthError(f"Role must be one of {', '.join(ROLES)}")
        if user.id == admin.id and role != "admin":
            raise AuthError("You cannot remove your own admin role")
        user.role = role
    if lines is not None:
        user.lines = _check_lines(lines)
    if is_active is not None:
        if user.id == admin.id and not is_active:
            raise AuthError("You cannot disable your own account")
        user.is_active = is_active
    after = {"role": user.role, "lines": user.lines, "is_active": user.is_active}
    audit(db, "user.updated", admin, target=f"user:{user.id}", ip=ip, detail={"before": before, "after": after},
          commit=False)
    db.commit()
    return user
