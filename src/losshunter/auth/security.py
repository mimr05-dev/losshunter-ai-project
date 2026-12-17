import base64
import hashlib
import hmac
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import jwt
from email_validator import EmailNotValidError, validate_email

from losshunter.config import settings

SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
PASSWORD_MIN_LENGTH = 10
COMMON_PASSWORDS = {"password123", "1234567890", "qwerty12345", "letmein123", "password1234",
                    "admin12345", "welcome123", "iloveyou123", "losshunter1"}


class AuthError(ValueError):
    pass


def hash_password(password: str) -> str:
    # scrypt from the standard library, stored as scrypt$n$r$p$salt$hash
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32)
    return "$".join(["scrypt", str(SCRYPT_N), str(SCRYPT_R), str(SCRYPT_P),
                     base64.b64encode(salt).decode(), base64.b64encode(digest).decode()])


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, digest = stored.split("$")
        if scheme != "scrypt":
            return False
        expected = base64.b64decode(digest)
        actual = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p),
                                dklen=len(expected))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


# Used to spend the same time on unknown emails as on real ones
DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def check_password_strength(password: str, email: str = "") -> None:
    if len(password) < PASSWORD_MIN_LENGTH:
        raise AuthError(f"Password must be at least {PASSWORD_MIN_LENGTH} characters")
    if len(password) > 128:
        raise AuthError("Password must be 128 characters or fewer")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise AuthError("Password must contain letters and numbers")
    if password.lower() in COMMON_PASSWORDS:
        raise AuthError("That password is too common")
    local = email.split("@")[0].lower()
    if local and len(local) >= 4 and local in password.lower():
        raise AuthError("Password must not contain your email name")


@lru_cache
def disposable_domains() -> frozenset[str]:
    path = settings.disposable_domains_path
    if not path.exists():
        return frozenset()
    lines = path.read_text(encoding="utf-8").splitlines()
    return frozenset(line.strip().lower() for line in lines if line.strip() and not line.startswith("#"))


def is_disposable(domain: str) -> bool:
    # Matches the domain and every parent domain against the blocklist
    parts = domain.lower().split(".")
    blocked = disposable_domains()
    return any(".".join(parts[i:]) in blocked for i in range(len(parts) - 1))


def normalise_email(email: str, block_disposable: bool = True) -> str:
    # Validates the address format, optionally checks DNS, and blocks disposable domains
    try:
        result = validate_email(email.strip(), check_deliverability=settings.email_check_deliverability)
    except EmailNotValidError as exc:
        raise AuthError(f"Email address is not valid: {exc}") from exc
    normalised = result.normalized.lower()
    if block_disposable and is_disposable(result.domain):
        raise AuthError("Disposable or temporary email addresses are not allowed")
    return normalised


def create_access_token(user_id: int, role: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user_id), "role": role, "iat": now, "jti": uuid.uuid4().hex,
               "exp": now + timedelta(minutes=settings.access_token_minutes)}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm],
                          options={"require": ["exp", "sub"]})
    except jwt.PyJWTError as exc:
        raise AuthError("Invalid or expired session") from exc


def new_email_token() -> tuple[str, str]:
    # Returns the token sent by email and the hash stored in the database
    token = secrets.token_urlsafe(32)
    return token, hashlib.sha256(token.encode()).hexdigest()


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
