import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.exceptions import BarbarikError
from app.core.logging import configure_logging, record_system_error
from app.integrations.storage.local import LocalStorageBackend

logger = logging.getLogger("barbarik.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(debug=settings.DEBUG)
    if settings.STORAGE_BACKEND == "local":
        LocalStorageBackend(settings.STORAGE_LOCAL_ROOT)
    logger.info(
        "BARBARIK AI backend started",
        extra={"environment": settings.APP_ENV, "dialect": settings.database_dialect},
    )
    yield
    logger.info("BARBARIK AI backend shutting down")


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.APP_NAME,
        description=f"{settings.APP_TAGLINE} — Complete 10-Module Hardware & Software Engineering Platform API.",
        version=settings.APP_VERSION,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        if "/workspaces/" in request.url.path and "/preview/" in request.url.path:
            allowed_frames = list(
                dict.fromkeys(
                    settings.cors_origins_list
                    + [
                        "https://barbarik-ai.vercel.app",
                        "https://*.vercel.app",
                        "http://localhost:5173",
                        "http://127.0.0.1:5173",
                    ]
                )
            )
            origins = " ".join(allowed_frames)
            response.headers["Content-Security-Policy"] = f"frame-ancestors 'self' {origins}"
        else:
            response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(self), geolocation=()"
        if request.url.path.startswith("/api/v1/auth"):
            response.headers["Cache-Control"] = "no-store"
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_origin_regex=settings.CORS_ORIGIN_REGEX or None,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.exception_handler(BarbarikError)
    async def handle_barbarik_error(request: Request, exc: BarbarikError) -> JSONResponse:
        if exc.status_code >= 500:
            record_system_error("api", exc.code, exc.message, exc.status_code, str(request.url.path))
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
            },
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server exception", exc_info=exc)
        record_system_error("unhandled", "INTERNAL_SERVER_ERROR", str(exc), 500, str(request.url.path))
        return JSONResponse(
            status_code=500,
            content={
                "code": "INTERNAL_SERVER_ERROR",
                "message": "An unexpected internal error occurred.",
                "details": {},
            },
        )

    @app.get("/", tags=["Root"])
    def root() -> dict:
        return {
            "app": settings.APP_NAME,
            "tagline": settings.APP_TAGLINE,
            "version": settings.APP_VERSION,
            "docs": "/docs",
            "health": f"{settings.API_V1_PREFIX}/health",
        }

    app.include_router(api_router, prefix=settings.API_V1_PREFIX)
    return app


app = create_app()
