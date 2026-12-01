from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from store_inventory.catalog.repository import SqlAlchemyProductRepository
from store_inventory.core.database import Base
from store_inventory.core.exceptions import ConflictError
from store_inventory.core.seed import SEED_PRODUCTS, seed_initial_products
from store_inventory.sales.repository import SqlAlchemyUnitOfWork
from store_inventory.sales.services import SaleLineRequest, SalesService


@pytest.mark.asyncio
async def test_seed_catalog_and_transactional_sales_on_sqlite(tmp_path: Path) -> None:
    db_file = tmp_path / "integration_test.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}")

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async with session_factory() as session:
        repo = SqlAlchemyProductRepository(session)
        inserted = await seed_initial_products(repo)
        await session.commit()
        assert inserted == len(SEED_PRODUCTS)

        # Повторный запуск сида идемпотентен
        inserted_again = await seed_initial_products(repo)
        assert inserted_again == 0

        items, total = await repo.list_products(category="Молочні", limit=10, offset=0)
        assert total == 5
        assert len(items) == 5

        milk_product = await repo.get_by_sku("MILK-001")
        assert milk_product is not None
        assert milk_product.id is not None
        milk_id = milk_product.id

    uow = SqlAlchemyUnitOfWork(session_factory)
    sales_service = SalesService(uow)

    sale = await sales_service.process_sale(
        idempotency_key="pos-check-001",
        lines=[SaleLineRequest(product_id=milk_id, quantity=3)],
    )
    assert sale.id is not None
    assert sale.total_amount == Decimal("126.00")

    # Повторный чек с тем же ключом не списывает товар повторно
    duplicate = await sales_service.process_sale(
        idempotency_key="pos-check-001",
        lines=[SaleLineRequest(product_id=milk_id, quantity=3)],
    )
    assert duplicate.id == sale.id

    async with session_factory() as session:
        repo = SqlAlchemyProductRepository(session)
        updated_milk = await repo.get_by_sku("MILK-001")
        assert updated_milk is not None
        assert updated_milk.stock_qty == 32

    # Попытка продать больше, чем есть на остатке, откатывает транзакцию
    with pytest.raises(ConflictError):
        await sales_service.process_sale(
            idempotency_key="pos-check-002",
            lines=[SaleLineRequest(product_id=milk_id, quantity=999)],
        )

    await engine.dispose()
