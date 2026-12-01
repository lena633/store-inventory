from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from store_inventory.api.routes import router as api_router
from store_inventory.api.web_routes import web_router
from store_inventory.catalog.repository import ProductModel, SqlAlchemyProductRepository  # noqa: F401
from store_inventory.core.config import Settings
from store_inventory.core.database import Base, create_engine_and_session_factory
from store_inventory.core.exceptions import StoreError
from store_inventory.core.seed import seed_initial_products
from store_inventory.sales.repository import SaleItemModel, SaleModel  # noqa: F401

logger = structlog.get_logger(__name__)


def create_app(database_url: str | None = None, *, seed_demo_data: bool = True) -> FastAPI:
    settings = Settings()
    db_url = database_url or settings.database_url.get_secret_value()
    engine, session_factory = create_engine_and_session_factory(db_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.engine = engine
        app.state.session_factory = session_factory

        if db_url.startswith("sqlite"):
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)

        if seed_demo_data:
            async with session_factory() as session:
                repo = SqlAlchemyProductRepository(session)
                await seed_initial_products(repo)
                await session.commit()

        logger.info("application_started", app_name=settings.app_name)
        yield
        await engine.dispose()
        logger.info("application_stopped")

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Серверний застосунок обліку товарів, прайс-листів та продажів.",
        lifespan=lifespan,
    )

    @app.exception_handler(StoreError)
    async def store_error_handler(request: Request, exc: StoreError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            media_type="application/problem+json",
            content={
                "type": exc.error_type,
                "title": exc.title,
                "status": exc.status_code,
                "detail": exc.detail,
                "instance": str(request.url.path),
            },
        )

    app.include_router(api_router)
    app.include_router(web_router)
    return app


app = create_app()
