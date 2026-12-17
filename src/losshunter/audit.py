import logging

from sqlalchemy.orm import Session

from losshunter.models import AuditLog, User

logger = logging.getLogger("losshunter.audit")


def audit(db: Session, action: str, user: User | None = None, target: str | None = None,
          detail: dict | None = None, ip: str | None = None, email: str | None = None,
          commit: bool = True) -> None:
    # Records who did what, to what, and from where
    entry = AuditLog(
        user_id=user.id if user else None,
        email=(user.email if user else email),
        action=action,
        target=target,
        detail=detail or {},
        ip=ip,
    )
    db.add(entry)
    if commit:
        db.commit()
    logger.info("audit %s user=%s target=%s", action, entry.email, target)
