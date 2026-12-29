"""Versioned API v1 router."""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    admin,
    auth,
    chat,
    dashboard,
    industries,
    locations,
    models,
    occupations,
    recommendations,
    skills,
    sources,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(dashboard.router)
api_router.include_router(occupations.router)
api_router.include_router(industries.router)
api_router.include_router(skills.router)
api_router.include_router(locations.router)
api_router.include_router(recommendations.router)
api_router.include_router(chat.router)
api_router.include_router(sources.router)
api_router.include_router(models.router)
api_router.include_router(admin.router)
