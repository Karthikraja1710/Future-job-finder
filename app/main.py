"""FastAPI main application entrypoint serving REST APIs and Jinja2 dashboard pages."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, text

import app.database.models  # noqa: F401
from app.api.v1.router import api_router
from app.config.logging import configure_logging
from app.config.settings import get_settings
from app.database.base import Base
from app.database.models import User
from app.database.session import engine, session_scope
from app.security.auth import hash_password
from app.security.rate_limit import RateLimitMiddleware
from app.services.scheduler import start_scheduler, stop_scheduler

logger = logging.getLogger(__name__)
BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = BASE_DIR / "frontend" / "templates"
STATIC_DIR = BASE_DIR / "frontend" / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level, json_logs=settings.app_env == "production")
    settings.ensure_directories()
    Base.metadata.create_all(bind=engine)

    # Optional dev-only admin bootstrap when explicitly configured
    if settings.seed_admin and settings.admin_password:
        with session_scope() as db:
            existing = db.scalar(select(User).where(User.email == settings.admin_email.lower()))
            if not existing:
                db.add(
                    User(
                        email=settings.admin_email.lower(),
                        full_name="System Administrator",
                        hashed_password=hash_password(settings.admin_password),
                        role="admin",
                        is_active=True,
                    )
                )
                logger.info("Bootstrapped admin account %s from environment.", settings.admin_email)

    start_scheduler()
    try:
        yield
    finally:
        await stop_scheduler()


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Evidence-grounded employment analytics, time-series forecasting, industry turning-point "
            "detection, NLP skill intelligence, hybrid career recommendations, and RAG AI assistant."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
    application.add_middleware(RateLimitMiddleware, requests_per_minute=settings.rate_limit_requests_per_minute)

    @application.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    @application.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": f"http_{exc.status_code}", "message": str(exc.detail)}},
        )

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(_request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "validation_error",
                    "message": "Request validation failed.",
                    "details": exc.errors(),
                }
            },
        )

    application.include_router(api_router)

    if STATIC_DIR.exists():
        application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

    @application.get("/health", tags=["System"])
    def health():
        db_ok = True
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception:
            db_ok = False
        return {
            "status": "healthy" if db_ok else "degraded",
            "database": "connected" if db_ok else "unreachable",
            "version": settings.app_version,
        }

    # Serve all 11 dashboard pages
    pages: list[tuple[str, str, str, str]] = [
        ("/", "pages/landing.html", "Welcome", "landing"),
        ("/dashboard", "pages/dashboard.html", "Overview Dashboard", "dashboard"),
        ("/forecasts", "pages/forecasts.html", "Job Demand Forecasts", "forecasts"),
        ("/industries", "pages/industries.html", "Industry Intelligence", "industries"),
        ("/skills", "pages/skills.html", "Skill Intelligence", "skills"),
        ("/geography", "pages/geography.html", "Geographic Intelligence", "geography"),
        ("/recommendations", "pages/recommendations.html", "Career Recommendations", "recommendations"),
        ("/assistant", "pages/assistant.html", "AI Career Assistant", "assistant"),
        ("/models", "pages/models.html", "Model Performance", "models"),
        ("/sources", "pages/sources.html", "Data Sources & Methodology", "sources"),
        ("/admin", "pages/admin.html", "Admin Dashboard", "admin"),
    ]

    def _register_page(route: str, tpl: str, title: str, active_nav: str):
        @application.get(route, response_class=HTMLResponse, include_in_schema=False)
        async def _render(request: Request):
            return templates.TemplateResponse(
                request=request,
                name=tpl,
                context={
                    "page_title": title,
                    "active_nav": active_nav,
                    "app_name": settings.app_name,
                    "app_version": settings.app_version,
                    "llm_provider": settings.llm_provider,
                },
            )

    for route, tpl, title, nav_key in pages:
        _register_page(route, tpl, title, nav_key)

    return application


app = create_app()
