import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from losshunter.config import settings
from losshunter.db import check_database, create_tables
from losshunter.factory import FactoryNotConfigured
from losshunter.routers import admin, auth, chat, dashboard, ingest, losses, notes, reports, setup

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("losshunter.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Creates missing tables when the API starts
    try:
        create_tables()
    except Exception as exc:
        logger.error("Could not prepare the database: %s", exc)
    yield


app = FastAPI(
    title=settings.app_name,
    description="Finds where SME factories lose money on downtime and energy, and explains why.",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH"],
    allow_headers=["Authorization", "Content-Type", "X-API-Key"],
)


@app.middleware("http")
async def limit_body_and_add_headers(request: Request, call_next):
    # Rejects oversized requests early and adds basic security headers
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > (settings.max_upload_mb + 1) * 1024 * 1024:
        return JSONResponse(status_code=413, content={"detail": "Request body is too large"})
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    # Returns short, readable validation errors without echoing large inputs
    errors = [{"field": ".".join(str(p) for p in e["loc"] if p != "body"), "message": e["msg"]}
              for e in exc.errors()[:20]]
    return JSONResponse(status_code=422, content={"detail": errors})


@app.exception_handler(FactoryNotConfigured)
async def factory_not_configured(request: Request, exc: FactoryNotConfigured):
    # Tells the website to open the setup wizard instead of failing
    return JSONResponse(status_code=409, content={"detail": str(exc), "setup_required": True})


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception):
    # Logs the error and returns a generic message so internals are not exposed
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Something went wrong. It has been logged."})


@app.get("/api/health")
def health():
    # Reports whether the API is up, the database is reachable and AI is configured
    db_ok = check_database()
    return {
        "status": "ok" if db_ok else "degraded",
        "database": "connected" if db_ok else "unreachable",
        "ai": "configured" if settings.llm_enabled else "not configured",
        "llm_provider": settings.llm_provider,
    }


app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(losses.router)
app.include_router(notes.router)
app.include_router(setup.router)
app.include_router(reports.router)
app.include_router(chat.router)
app.include_router(ingest.router)
app.include_router(admin.router)
