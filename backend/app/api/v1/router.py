from fastapi import APIRouter

from app.api.v1.endpoints.activity import router as activity_router
from app.api.v1.endpoints.github import router as github_router
from app.api.v1.endpoints.health import router as health_router
from app.api.v1.endpoints.leetcode import router as leetcode_router
from app.api.v1.endpoints.profiles import router as profiles_router
from app.api.v1.endpoints.sync import router as sync_router

# Phase 1C.2 activates unified activity calendar, summary, streak, and rebuild routes.
api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(profiles_router)
api_v1_router.include_router(github_router)
api_v1_router.include_router(leetcode_router)
api_v1_router.include_router(sync_router)
api_v1_router.include_router(activity_router)
