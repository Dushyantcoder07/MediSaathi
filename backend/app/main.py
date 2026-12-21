"""FastAPI application factory."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import router as v1_router
from app.config import Settings
from app.database import init_db, make_engine, make_session_factory
from app.errors import register_error_handlers
from app.knowledge.seed import seed_knowledge_base
from app.llm_gateway import registered_names
from app.logging_config import setup_logging

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db(app.state.engine)
    # Seed the demonstration knowledge base when the tables are empty (Requirement 6.8).
    # Invalid records are skipped by the loader, so a bad seed file cannot stop startup.
    try:
        with app.state.session_factory() as session:
            seed_knowledge_base(session)
    except Exception:
        logger.exception("Knowledge base seeding failed")
    provider_name = app.state.settings.llm_provider.strip().lower()
    if provider_name and provider_name not in registered_names():
        # Requirement 29.10: log the valid names and keep starting.
        logger.warning(
            "LLM_PROVIDER %s is not registered. Registered providers: %s",
            provider_name,
            ", ".join(registered_names()),
        )
    logger.info("MediSaathi API started")
    yield
    app.state.engine.dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    setup_logging(settings.secret_values())

    app = FastAPI(title="MediSaathi API", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = make_engine(settings.database_url)
    app.state.session_factory = make_session_factory(app.state.engine)

    register_error_handlers(app)
    # Added after the error handlers, so CORS is the outermost middleware.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    app.include_router(v1_router, prefix="/api/v1")
    return app


app = create_app()
