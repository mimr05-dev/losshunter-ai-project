from fastapi import APIRouter, Depends

from losshunter.auth.deps import get_current_user, require_role
from losshunter.factory import factory_configured, starter_factory
from losshunter.models import User
from losshunter.ratelimit import rate_limit

router = APIRouter(prefix="/api/setup", tags=["setup"], dependencies=[Depends(rate_limit())])


@router.get("/status")
def status(user: User = Depends(get_current_user)):
    # Whether factory settings exist yet; until they do, the website opens the setup wizard
    return {"configured": factory_configured()}


@router.get("/template")
def template(user: User = Depends(require_role("admin"))):
    # Draft settings for the wizard: general defaults with no company, lines or alarm codes yet
    return starter_factory()
