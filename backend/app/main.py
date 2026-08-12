from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.modules.admin.router import router as admin_router
from app.modules.brokers.router import router as brokers_router
from app.modules.decisions.router import router as decisions_router
from app.modules.identity.router import router as identity_router
from app.modules.imports.router import router as imports_router
from app.modules.market.router import router as market_router
from app.modules.notifications.router import router as notifications_router
from app.modules.portfolio.router import router as portfolio_router
from app.modules.reviews.router import router as reviews_router
from app.modules.v2.router import router as v2_router

settings = get_settings()
app = FastAPI(
    title="投律 API",
    version="2.0.0",
    docs_url="/api/docs" if not settings.is_production else None,
    redoc_url=None,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Content-Type",
        "X-CSRF-Token",
        "Idempotency-Key",
        "If-Match",
        "If-Match-Version",
    ],
)


@app.middleware("http")
async def request_context(request: Request, call_next):  # type: ignore[no-untyped-def]
    request_id = request.headers.get("X-Request-ID", str(uuid4()))
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    )
    if settings.is_production:
        response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(Exception)
async def unhandled_exception(request: Request, exc: Exception) -> JSONResponse:
    request_id = request.headers.get("X-Request-ID")
    return JSONResponse(
        status_code=500,
        content={
            "detail": {
                "code": "INTERNAL_ERROR",
                "message": "服务暂时不可用",
                "request_id": request_id,
            }
        },
    )


@app.get("/api/v2/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok", "service": "investment-review-assistant"}


API_V2 = "/api/v2"
app.include_router(identity_router, prefix=API_V2)
app.include_router(v2_router, prefix=API_V2)
app.include_router(market_router, prefix=API_V2)
app.include_router(decisions_router, prefix=API_V2)
app.include_router(portfolio_router, prefix=API_V2)
app.include_router(reviews_router, prefix=API_V2)
app.include_router(imports_router, prefix=API_V2)
app.include_router(notifications_router, prefix=API_V2)
app.include_router(brokers_router, prefix=API_V2)
app.include_router(admin_router, prefix=API_V2)
