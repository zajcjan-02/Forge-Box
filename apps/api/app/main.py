from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.router import api_router
from app.api.v1.health import router as health_router
from app.core.config import get_settings
from app.db.session import get_session_factory
from app.services.agents import ensure_dev_join_token
from app.services.local_node import ensure_local_node
from app.services.node_host_info import refresh_local_node_host_info


@asynccontextmanager
async def lifespan(_: FastAPI):
    session_factory = get_session_factory()
    settings = get_settings()

    with session_factory() as session:
        ensure_local_node(session)
        refresh_local_node_host_info(session, settings)
        if settings.forgebox_enable_dev_join_token and settings.forgebox_dev_join_token:
            ensure_dev_join_token(session, settings.forgebox_dev_join_token)

    yield


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
    )
    application.include_router(health_router)
    application.include_router(api_router, prefix=settings.api_v1_prefix)
    return application


app = create_app()
