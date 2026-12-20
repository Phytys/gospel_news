from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import db
from .rate_limit import ProviderUnavailable, RateLimited
from .routers import v1
from .settings import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.validate_runtime("gospel_api")
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
if settings.origins:
    app.add_middleware(CORSMiddleware, allow_origins=settings.origins, allow_credentials=False,
                       allow_methods=["GET", "POST"], allow_headers=["Content-Type"])


@app.middleware("http")
async def request_boundary(request: Request, call_next):
    if request.method == "POST":
        if request.headers.get("origin") and request.headers["origin"] not in settings.origins:
            return error(403)
        if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
            return error(415)
        length = request.headers.get("content-length", "")
        if not length.isascii() or not length.isdigit() or len(length) > 5 or int(length) > 32768:
            return error(413)
    try:
        async with asyncio.timeout(80):
            result = await call_next(request)
    except Exception:
        # Do not let exception messages with private provider or SQL data reach server logs.
        return error(503)
    result.headers.update({"Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                           "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY"})
    return result


app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.hosts, www_redirect=False)
app.include_router(v1.router, prefix=settings.api_v1_prefix)


def error(status: int):
    return JSONResponse({"detail": "Request unavailable"}, status_code=status, headers={"Cache-Control": "no-store"})


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return error(422)


@app.exception_handler(ProviderUnavailable)
@app.exception_handler(db.NotReady)
@app.exception_handler(SQLAlchemyError)
async def temporarily_unavailable(request, exc):
    return error(429 if isinstance(exc, RateLimited) else 503)


@app.get("/health")
async def health():
    return {"ok": True}


@app.get("/ready", dependencies=[Depends(db.get_session)])
async def ready():
    return {"ok": True}
