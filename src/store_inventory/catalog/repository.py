from decimal import Decimal

from sqlalchemy import CheckConstraint, Index, Integer, Numeric, String, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from store_inventory.catalog.domain import Product
from store_inventory.core.database import Base


class ProductModel(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sku: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    purchase_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    sale_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    stock_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    supplier_name: Mapped[str] = mapped_column(String(255), nullable=False)

    __table_args__ = (
        CheckConstraint("purchase_price >= 0", name="ck_products_purchase_price_non_neg"),
        CheckConstraint("sale_price >= 0", name="ck_products_sale_price_non_neg"),
        CheckConstraint("stock_qty >= 0", name="ck_products_stock_qty_non_neg"),
        Index("ix_products_category_name", "category", "name"),
    )


class SqlAlchemyProductRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: ProductModel) -> Product:
        return Product(
            id=row.id,
            sku=row.sku,
            name=row.name,
            category=row.category,
            purchase_price=row.purchase_price,
            sale_price=row.sale_price,
            stock_qty=row.stock_qty,
            supplier_name=row.supplier_name,
        )

    async def get_by_id(self, product_id: int) -> Product | None:
        row = await self._session.get(ProductModel, product_id)
        return self._to_domain(row) if row is not None else None

    async def get_by_sku(self, sku: str) -> Product | None:
        stmt = select(ProductModel).where(ProductModel.sku == sku.strip().upper())
        row = (await self._session.execute(stmt)).scalar_one_or_none()
        return self._to_domain(row) if row is not None else None

    async def get_many_by_ids_for_update(self, product_ids: list[int]) -> list[Product]:
        if not product_ids:
            return []
        stmt = (
            select(ProductModel)
            .where(ProductModel.id.in_(product_ids))
            .order_by(ProductModel.id.asc())
            .with_for_update()
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return [self._to_domain(r) for r in rows]

    async def list_products(
        self,
        *,
        search: str | None = None,
        category: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Product], int]:
        stmt = select(ProductModel)
        count_stmt = select(func.count(ProductModel.id))

        if category:
            stmt = stmt.where(ProductModel.category == category.strip())
            count_stmt = count_stmt.where(ProductModel.category == category.strip())

        if search:
            pattern = f"%{search.strip()}%"
            cond = or_(ProductModel.name.ilike(pattern), ProductModel.sku.ilike(pattern))
            stmt = stmt.where(cond)
            count_stmt = count_stmt.where(cond)

        total = int((await self._session.execute(count_stmt)).scalar_one())
        stmt = stmt.order_by(ProductModel.id.asc()).limit(limit).offset(offset)
        rows = (await self._session.execute(stmt)).scalars().all()
        return [self._to_domain(r) for r in rows], total

    async def save(self, product: Product) -> Product:
        if product.id is None:
            row = ProductModel(
                sku=product.sku,
                name=product.name,
                category=product.category,
                purchase_price=product.purchase_price,
                sale_price=product.sale_price,
                stock_qty=product.stock_qty,
                supplier_name=product.supplier_name,
            )
            self._session.add(row)
            await self._session.flush()
            product.id = row.id
            return product

        existing = await self._session.get(ProductModel, product.id)
        if existing is not None:
            existing.sku = product.sku
            existing.name = product.name
            existing.category = product.category
            existing.purchase_price = product.purchase_price
            existing.sale_price = product.sale_price
            existing.stock_qty = product.stock_qty
            existing.supplier_name = product.supplier_name
            await self._session.flush()
        return product

    async def delete(self, product_id: int) -> bool:
        existing = await self._session.get(ProductModel, product_id)
        if existing is None:
            return False
        await self._session.delete(existing)
        await self._session.flush()
        return True
