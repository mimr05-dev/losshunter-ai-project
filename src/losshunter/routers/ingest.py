import hmac
from dataclasses import asdict

from fastapi import APIRouter, Body, Depends, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from losshunter.ai.bills import BillReadError, ocr_image, read_bill
from losshunter.audit import audit
from losshunter.auth.deps import get_current_user
from losshunter.auth.security import AuthError, decode_access_token
from losshunter.config import settings
from losshunter.db import get_db
from losshunter.ingest.files import FileFormatError, read_table
from losshunter.ingest.pipeline import ingest_rows
from losshunter.ingest.schemas import RECORD_MODELS
from losshunter.models import User
from losshunter.ratelimit import client_ip, rate_limit

router = APIRouter(prefix="/api/ingest", tags=["ingest"])

MAX_JSON_ROWS = 5000
TEMPLATES = {
    "events": "machine_code,start_at,end_at,state,reason_code,planned\n"
              "M2-03,2026-12-01 07:00:00,2026-12-01 09:10:00,run,,false\n"
              "M2-03,2026-12-01 09:10:00,2026-12-01 09:55:00,stop,H-21,false\n",
    "counts": "machine_code,shift_date,shift_code,total_count,scrap_count\nM2-03,2026-12-01,A,780,12\n",
    "meter": "machine_code,read_at,kwh\nM2-03,2026-12-01 07:00:00,15.6\nM2-03,2026-12-01 07:30:00,15.9\n",
    "notes": "line_code,machine_code,shift_date,shift_code,author,author_position,text\n"
             "L2,M2-03,2026-12-01,A,Aminah,Operator,H-21 again on M2-03 and reset the heater controller.\n",
    "bills": "period,kwh,amount_rm,max_demand_kw,raw_text\n2026-12,120500,41850.20,640.5,\n",
}


def _check_kind(kind: str) -> None:
    if kind not in RECORD_MODELS:
        raise HTTPException(status_code=404, detail=f"Unknown data type; use one of {', '.join(RECORD_MODELS)}")


def ingest_caller(request: Request, x_api_key: str | None = Header(default=None),
                  db: Session = Depends(get_db)) -> User | None:
    # Machines may send an ingest API key; people need a manager or admin login
    if x_api_key:
        if settings.ingest_api_key and hmac.compare_digest(x_api_key, settings.ingest_api_key):
            return None
        raise HTTPException(status_code=401, detail="Invalid API key")
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Not logged in")
    try:
        payload = decode_access_token(header[7:].strip())
    except AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    user = db.get(User, int(payload["sub"]))
    if user is None or not user.is_active or user.role not in ("manager", "admin"):
        raise HTTPException(status_code=403, detail="Only managers and admins can load data")
    return user


@router.get("/templates/{kind}", response_class=PlainTextResponse)
def template(kind: str, user: User = Depends(get_current_user)):
    # CSV template with the expected columns and one example row
    _check_kind(kind)
    return PlainTextResponse(TEMPLATES[kind], media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{kind}-template.csv"'})


@router.post("/bill", dependencies=[Depends(rate_limit("upload"))])
async def upload_bill(request: Request, file: UploadFile = File(...),
                      caller: User | None = Depends(ingest_caller), db: Session = Depends(get_db)):
    # Reads a bill image or text file with OCR, screens it, extracts the fields and stores it
    content = await file.read(8 * 1024 * 1024 + 1)
    name = (file.filename or "").lower()
    try:
        if name.endswith(".txt"):
            text = content.decode("utf-8", errors="replace")
        elif name.endswith((".png", ".jpg", ".jpeg")):
            text = ocr_image(content)
        else:
            raise BillReadError("Upload a .png, .jpg or .txt bill")
        row, method, screen = read_bill(text)
    except BillReadError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    summary = ingest_rows(db, "bills", [row], "upload", extracted_by=method)
    audit(db, "ingest.bill", caller, target=row["period"], ip=client_ip(request),
          detail={"method": method, "screen": screen, "rejected": summary.rejected})
    return {"bill": {k: v for k, v in row.items() if k != "raw_text"}, "method": method, "screen": screen,
            **asdict(summary)}


@router.post("/{kind}", dependencies=[Depends(rate_limit("upload"))])
def ingest_json(kind: str, request: Request, rows: list[dict] = Body(..., max_length=MAX_JSON_ROWS),
                caller: User | None = Depends(ingest_caller), db: Session = Depends(get_db)):
    # REST adapter: accepts a JSON list of rows in the CSV template format
    _check_kind(kind)
    summary = ingest_rows(db, kind, rows, "api")
    audit(db, "ingest.api", caller, target=kind, ip=client_ip(request),
          detail={k: v for k, v in asdict(summary).items() if k != "errors"},
          email=None if caller else "api-key")
    return asdict(summary)


@router.post("/upload/{kind}", dependencies=[Depends(rate_limit("upload"))])
async def upload(kind: str, request: Request, file: UploadFile = File(...),
                 caller: User | None = Depends(ingest_caller), db: Session = Depends(get_db)):
    # CSV or Excel upload adapter
    _check_kind(kind)
    content = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File is larger than {settings.max_upload_mb} MB")
    try:
        rows = read_table(file.filename or "", content, settings.max_upload_rows)
    except FileFormatError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    summary = ingest_rows(db, kind, rows, "upload", first_row=2)
    audit(db, "ingest.upload", caller, target=kind, ip=client_ip(request),
          detail={"file": (file.filename or "")[:100],
                  **{k: v for k, v in asdict(summary).items() if k != "errors"}})
    return asdict(summary)
