from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from ..config import settings
from ..database import check_db_connection
from ..messaging import Publisher
from .api.db import engine as api_engine
from .api.routers import router as api_router
from .webhook_service.db import engine as webhook_engine
from .webhook_service.router import router as webhook_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    await check_db_connection(webhook_engine)
    await check_db_connection(api_engine)
    publisher = Publisher()
    await publisher.start()
    app.state.publisher = publisher
    yield
    await publisher.stop()
    await webhook_engine.dispose()
    await api_engine.dispose()


app = FastAPI(lifespan=lifespan)


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(webhook_router)
app.include_router(api_router)
