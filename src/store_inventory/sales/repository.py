from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column, relationship, selectinload

from store_inventory.catalog.ports import ProductRepositoryProtocol
from store_inventory.catalog.repository import SqlAlchemyProductRepository
from store_inventory.core.database import Base
from store_inventory.sales.domain import Sale, SaleItem
from store_inventory.sales.ports import SaleRepositoryProtocol


class SaleModel(Base):
    __tablename__ = "sales"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    idempotency_key: Mapped[str] = mapped_column(
        String(128), unique=True, nullable=False, index=True
    )
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

    items: Mapped[list["SaleItemModel"]] = relationship(
        back_populates="sale", cascade="all, delete-orphan", lazy="selectin"
    )


class SaleItemModel(Base):
    __tablename__ = "sale_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sale_id: Mapped[int] = mapped_column(
        ForeignKey("sales.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    sku: Mapped[str] = mapped_column(String(64), nullable=False)
    product_name: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    sale: Mapped[SaleModel] = relationship(back_populates="items")


class SqlAlchemySaleRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: SaleModel) -> Sale:
        items = [
            SaleItem(
                product_id=item.product_id,
                sku=item.sku,
                product_name=item.product_name,
                quantity=item.quantity,
                unit_price=item.unit_price,
            )
            for item in row.items
        ]
        return Sale(
            id=row.id,
            idempotency_key=row.idempotency_key,
            items=items,
            created_at=row.created_at,
        )

    async def get_by_idempotency_key(self, idempotency_key: str) -> Sale | None:
        stmt = (
            select(SaleModel)
            .options(selectinload(SaleModel.items))
            .where(SaleModel.idempotency_key == idempotency_key.strip())
        )
        row = (await self._session.execute(stmt)).scalar_one_or_none()
        return self._to_domain(row) if row is not None else None

    async def save(self, sale: Sale) -> Sale:
        row = SaleModel(
            idempotency_key=sale.idempotency_key,
            total_amount=sale.total_amount,
            created_at=sale.created_at,
            items=[
                SaleItemModel(
                    product_id=item.product_id,
                    sku=item.sku,
                    product_name=item.product_name,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                )
                for item in sale.items
            ],
        )
        self._session.add(row)
        await self._session.flush()
        sale.id = row.id
        return sale

    async def list_sales(self, *, limit: int = 20, offset: int = 0) -> tuple[list[Sale], int]:
        total = int((await self._session.execute(select(func.count(SaleModel.id)))).scalar_one())
        stmt = (
            select(SaleModel)
            .options(selectinload(SaleModel.items))
            .order_by(SaleModel.id.desc())
            .limit(limit)
            .offset(offset)
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return [self._to_domain(r) for r in rows], total


class SqlAlchemyUnitOfWork:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory
        self._session: AsyncSession | None = None

    @asynccontextmanager
    async def begin(self) -> AsyncIterator[None]:
        async with self._session_factory() as session:
            self._session = session
            self.products: ProductRepositoryProtocol = SqlAlchemyProductRepository(session)
            self.sales: SaleRepositoryProtocol = SqlAlchemySaleRepository(session)
            try:
                yield
            except Exception:
                await session.rollback()
                raise
            finally:
                self._session = None

    async def commit(self) -> None:
        if self._session is not None:
            await self._session.commit()

    async def rollback(self) -> None:
        if self._session is not None:
            await self._session.rollback()
