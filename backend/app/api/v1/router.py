from fastapi import APIRouter

from app.api.v1.routes import auth, conversations, health, messages

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(conversations.router)
api_router.include_router(messages.router)
