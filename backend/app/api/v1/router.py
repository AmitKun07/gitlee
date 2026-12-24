from fastapi import APIRouter

from app.api.v1.endpoints.activity import router as activity_router
from app.api.v1.endpoints.ai import router as ai_router
from app.api.v1.endpoints.analytics import router as analytics_router
from app.api.v1.endpoints.comparison import router as comparison_router
from app.api.v1.endpoints.github import router as github_router
from app.api.v1.endpoints.goals import router as goals_router
from app.api.v1.endpoints.health import router as health_router
from app.api.v1.endpoints.intelligence import router as intelligence_router
from app.api.v1.endpoints.leetcode import router as leetcode_router
from app.api.v1.endpoints.maintenance import router as maintenance_router
from app.api.v1.endpoints.profiles import router as profiles_router
from app.api.v1.endpoints.session import router as session_router
from app.api.v1.endpoints.shares import profile_share_router, public_share_router
from app.api.v1.endpoints.sync import router as sync_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(session_router)
api_v1_router.include_router(profiles_router)
api_v1_router.include_router(profile_share_router)
api_v1_router.include_router(public_share_router)
api_v1_router.include_router(goals_router)
api_v1_router.include_router(github_router)
api_v1_router.include_router(leetcode_router)
api_v1_router.include_router(sync_router)
api_v1_router.include_router(activity_router)
api_v1_router.include_router(comparison_router)
api_v1_router.include_router(analytics_router)
api_v1_router.include_router(intelligence_router)
api_v1_router.include_router(ai_router)
api_v1_router.include_router(maintenance_router)
