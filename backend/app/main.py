"""FastAPI main application: entry point, CORS, lifespan, and router mounting."""
import logging
import time
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

import app.models  # Register all models for DB table creation
from app.core.config import get_settings
from app.core.database import init_db
from app.core.redis import close_redis
from app.api.router import api_router

settings = get_settings()

logging.basicConfig(
    level=logging.INFO if not settings.DEBUG else logging.DEBUG,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


STARTUP_TTS_FILLER_PHRASES = (
    "لحظة من فضلك، جاري تأكيد الطلب وإرساله إلى المطبخ.",
    "لحظة من فضلك، أحول طلبكم إلى مسؤول الصالة.",
    "لحظة واحدة، أراجع حالة إلغاء الطلب.",
    "حاضر، جاري تسجيل بيانات الاستلام.",
    "لحظة من فضلك، جاري تسجيل طلبكم.",
    "لحظة واحدة، أحسب لكم الإجمالي.",
    "لحظة واحدة، أتحقق من حالة الطلب.",
    "لحظة واحدة، أراجع القائمة.",
)


async def _prewarm_startup_tts_fillers() -> None:
    """Pre-synthesize static conversational filler phrases in the background without blocking startup."""
    try:
        import asyncio
        from app.services import tts_service

        warmed = 0
        for phrase in STARTUP_TTS_FILLER_PHRASES:
            try:
                await tts_service.synthesize_speech(phrase)
                warmed += 1
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.debug(f"TTS filler pre-warm skipped for phrase: {exc}")
                break
        if warmed > 0:
            logger.info(f"Pre-warmed {warmed}/{len(STARTUP_TTS_FILLER_PHRASES)} static TTS filler phrases.")
    except asyncio.CancelledError:
        pass
    except Exception as exc:
        logger.debug(f"TTS filler pre-warm background task skipped: {exc}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle hooks."""
    import asyncio
    from app.services import tts_service

    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION} [env: {settings.ENVIRONMENT}]")
    await init_db()
    logger.info("Database tables created/verified")

    # Auto-seed initial restaurant data if database is empty on a fresh machine/container
    try:
        from app.core.database import AsyncSessionLocal
        from app.models.restaurant import Restaurant
        from sqlalchemy import select, func
        async with AsyncSessionLocal() as session:
            count = await session.scalar(select(func.count()).select_from(Restaurant))
            if count == 0:
                logger.info("Empty database detected on fresh machine. Auto-seeding default restaurant and menu...")
                from seed import seed
                await seed(reset=False)
                logger.info("Auto-seeding completed successfully.")
    except Exception as e:
        logger.warning(f"Auto-seed check skipped or failed: {e}")

    # Non-blocking TTS cache pre-warming for instant 0ms conversational filler phrases
    prewarm_task = None
    try:
        prewarm_task = asyncio.create_task(_prewarm_startup_tts_fillers())
    except Exception as e:
        logger.debug(f"Failed to schedule TTS pre-warm task: {e}")

    yield

    if prewarm_task and not prewarm_task.done():
        prewarm_task.cancel()
        try:
            await prewarm_task
        except (asyncio.CancelledError, Exception):
            pass

    try:
        close_fn = getattr(tts_service, "close_tts_http_session", None)
        if close_fn:
            await close_fn()
    except Exception as e:
        logger.debug(f"TTS HTTP session cleanup skipped: {e}")

    await close_redis()
    logger.info("Application shutdown complete")


# ── Security & Timing Middleware ─────────────────────────────────────────────
class SecurityAndTimingMiddleware(BaseHTTPMiddleware):
    """
    HTTP middleware to:
    1. Measure total request execution time and inject 'X-Process-Time-Ms'.
    2. Log warnings for slow requests (>500ms threshold).
    3. Inject essential HTTP security headers:
       - X-Content-Type-Options: nosniff
       - X-Frame-Options: DENY
       - X-XSS-Protection: 1; mode=block
       - Referrer-Policy: strict-origin-when-cross-origin
       - Permissions-Policy: geolocation=(), camera=(), microphone=(self)
       - Strict-Transport-Security: max-age=31536000; includeSubDomains (when HTTPS or production)
    """

    async def dispatch(self, request: Request, call_next):
        start_time = time.perf_counter()
        response = await call_next(request)
        process_time_ms = (time.perf_counter() - start_time) * 1000.0

        # Inject timing header
        response.headers["X-Process-Time-Ms"] = f"{process_time_ms:.2f}"

        # Slow request warning log (>500ms)
        if process_time_ms > 500.0:
            logger.warning(
                f"Slow request detected: {request.method} {request.url.path} "
                f"took {process_time_ms:.2f}ms (>500ms threshold)"
            )

        # Inject standard security headers
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), camera=(), microphone=(self)"

        # HSTS header for HTTPS or production deployments
        is_https = (
            request.url.scheme == "https"
            or request.headers.get("x-forwarded-proto", "").lower() == "https"
            or settings.is_production
        )
        if is_https:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

        return response


# Determine documentation endpoints visibility
# In production, docs are hidden unless explicitly enabled with DEBUG=True.
docs_enabled = not (settings.is_production and not settings.DEBUG)
docs_url = "/docs" if docs_enabled else None
redoc_url = "/redoc" if docs_enabled else None
openapi_url = "/openapi.json" if docs_enabled else None

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="AI-powered restaurant voice call center SaaS platform",
    docs_url=docs_url,
    redoc_url=redoc_url,
    openapi_url=openapi_url,
    lifespan=lifespan,
)

# CORS Middleware (innermost of added middlewares)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_origin_regex=settings.CORS_ORIGIN_REGEX if settings.CORS_ORIGIN_REGEX else None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# GZip Compression Middleware (compresses responses >= 500 bytes)
app.add_middleware(GZipMiddleware, minimum_size=500)

# Security and Timing Middleware (outermost: handles timing & sets headers on all responses)
app.add_middleware(SecurityAndTimingMiddleware)

# Mount API router
app.include_router(api_router)


@app.get("/health")
async def health_check():
    return {"status": "healthy", "version": settings.APP_VERSION}


@app.get("/")
async def root():
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs": docs_url,
        "health": "/health",
    }
