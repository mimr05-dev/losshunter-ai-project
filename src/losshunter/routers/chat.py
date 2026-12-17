from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from losshunter.ai.chat import answer_question
from losshunter.audit import audit
from losshunter.auth.deps import get_current_user
from losshunter.db import get_db
from losshunter.models import User
from losshunter.ratelimit import client_ip, rate_limit
from losshunter.schemas import ChatIn

router = APIRouter(prefix="/api/chat", tags=["chat"], dependencies=[Depends(rate_limit("chat"))])


@router.post("")
def chat(body: ChatIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # Answers a question from the data, with citations, or refuses safely
    result = answer_question(db, user, body.message, [turn.model_dump() for turn in body.history])
    audit(db, "chat.ask", user, ip=client_ip(request), detail={
        "status": result["status"], "question": body.message[:300],
        "citations": [c["id"] for c in result.get("citations", [])], "screen": result.get("screen", []),
    })
    return result
