from fastapi import APIRouter

from .admin.router import router as admin_router
from .auth.router import router as auth_router
from .chats.router import router as chats_router
from .events.router import router as events_router
from .repositories.router import router as repositories_router
from .subscriptions.router import router as subscriptions_router
from .users.router import router as users_router

router = APIRouter(prefix="/api")

for domain_router in (
    auth_router,
    users_router,
    events_router,
    chats_router,
    repositories_router,
    subscriptions_router,
    admin_router,
):
    router.include_router(domain_router)
