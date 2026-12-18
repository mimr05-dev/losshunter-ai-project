import secrets

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from losshunter.audit import audit
from losshunter.auth.deps import get_current_user, require_role
from losshunter.auth.security import AuthError
from losshunter.auth.service import create_user_direct
from losshunter.config import save_local_setting, settings
from losshunter.db import get_db
from losshunter.factory import factory_configured, starter_factory
from losshunter.models import User
from losshunter.ratelimit import rate_limit
from losshunter.schemas import FirstAdminIn

router = APIRouter(prefix="/api/setup", tags=["setup"], dependencies=[Depends(rate_limit())])


def needs_first_admin(db: Session) -> bool:
    # True only in the desktop app, until the first account is created
    return bool(settings.setup_code) and db.scalar(select(User.id).limit(1)) is None


@router.get("/status")
def status(user: User = Depends(get_current_user)):
    # Whether factory settings exist yet; until they do, the website opens the setup wizard
    return {"configured": factory_configured()}


@router.get("/first-run")
def first_run(db: Session = Depends(get_db)):
    # Whether this install still needs its first admin, and whether an AI key is set
    return {"needs_admin": needs_first_admin(db), "ai_configured": settings.llm_enabled}


@router.post("/first-admin", dependencies=[Depends(rate_limit("auth"))])
def first_admin(body: FirstAdminIn, db: Session = Depends(get_db)):
    # Creates the first admin with the setup code shown in the desktop app window, and saves the AI key
    if not needs_first_admin(db):
        raise HTTPException(status_code=409, detail="The first admin already exists. Log in instead.")
    if not secrets.compare_digest(body.setup_code.strip().upper(), settings.setup_code):
        raise HTTPException(status_code=403, detail="The setup code does not match the one in the LossHunter AI window.")
    try:
        user = create_user_direct(db, body.email, body.full_name, body.password, "admin", [])
    except AuthError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    settings.setup_code = ""
    key = body.openai_api_key.strip()
    if key:
        from losshunter.ai.llm import get_chat_model, get_embedder

        save_local_setting("OPENAI_API_KEY", key)
        get_chat_model.cache_clear()
        get_embedder.cache_clear()
    audit(db, "setup.first_admin", user, detail={"ai_key_saved": bool(key)})
    return {"email": user.email, "ai_configured": settings.llm_enabled}


@router.get("/template")
def template(user: User = Depends(require_role("admin"))):
    # Draft settings for the wizard: general defaults with no company, lines or alarm codes yet
    return starter_factory()
