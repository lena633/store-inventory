from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from store_inventory.catalog.ports import ProductRepositoryProtocol
from store_inventory.catalog.repository import SqlAlchemyProductRepository
from store_inventory.catalog.services import CatalogService
from store_inventory.imports.services import PriceImportService
from store_inventory.sales.ports import UnitOfWorkProtocol
from store_inventory.sales.repository import SqlAlchemyUnitOfWork
from store_inventory.sales.services import SalesService


def get_session_factory(request: Request) -> async_sessionmaker[AsyncSession]:
    factory: async_sessionmaker[AsyncSession] = request.app.state.session_factory
    return factory


async def get_db_session(
    factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
) -> AsyncIterator[AsyncSession]:
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def get_product_repository(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProductRepositoryProtocol:
    return SqlAlchemyProductRepository(session)


def get_catalog_service(
    repo: Annotated[ProductRepositoryProtocol, Depends(get_product_repository)],
) -> CatalogService:
    return CatalogService(repo)


def get_import_service(
    repo: Annotated[ProductRepositoryProtocol, Depends(get_product_repository)],
) -> PriceImportService:
    return PriceImportService(repo)


def get_unit_of_work(
    factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
) -> UnitOfWorkProtocol:
    return SqlAlchemyUnitOfWork(factory)


def get_sales_service(
    uow: Annotated[UnitOfWorkProtocol, Depends(get_unit_of_work)],
) -> SalesService:
    return SalesService(uow)
