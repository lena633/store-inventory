from decimal import Decimal

import structlog

from store_inventory.catalog.domain import Product
from store_inventory.catalog.ports import ProductRepositoryProtocol
from store_inventory.core.exceptions import ConflictError, EntityNotFoundError

logger = structlog.get_logger(__name__)


class CatalogService:
    def __init__(self, repo: ProductRepositoryProtocol) -> None:
        self._repo = repo

    async def create_product(
        self,
        *,
        sku: str,
        name: str,
        category: str,
        purchase_price: Decimal,
        sale_price: Decimal,
        stock_qty: int,
        supplier_name: str,
    ) -> Product:
        normalized_sku = sku.strip().upper()
        existing = await self._repo.get_by_sku(normalized_sku)
        if existing is not None:
            raise ConflictError(f"Товар з артикулом '{normalized_sku}' вже існує в каталозі.")

        product = Product(
            sku=normalized_sku,
            name=name,
            category=category,
            purchase_price=purchase_price,
            sale_price=sale_price,
            stock_qty=stock_qty,
            supplier_name=supplier_name,
        )
        saved = await self._repo.save(product)
        logger.info("product_created", sku=saved.sku, stock_qty=saved.stock_qty)
        return saved

    async def get_product(self, product_id: int) -> Product:
        product = await self._repo.get_by_id(product_id)
        if product is None:
            raise EntityNotFoundError(f"Товар з ID={product_id} не знайдено.")
        return product

    async def list_products(
        self,
        *,
        search: str | None = None,
        category: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Product], int]:
        return await self._repo.list_products(
            search=search, category=category, limit=limit, offset=offset
        )

    async def update_product(
        self,
        product_id: int,
        *,
        name: str | None = None,
        category: str | None = None,
        sale_price: Decimal | None = None,
        supplier_name: str | None = None,
    ) -> Product:
        product = await self.get_product(product_id)
        updated = Product(
            id=product.id,
            sku=product.sku,
            name=name if name is not None else product.name,
            category=category if category is not None else product.category,
            purchase_price=product.purchase_price,
            sale_price=sale_price if sale_price is not None else product.sale_price,
            stock_qty=product.stock_qty,
            supplier_name=supplier_name if supplier_name is not None else product.supplier_name,
        )
        return await self._repo.save(updated)

    async def delete_product(self, product_id: int) -> None:
        deleted = await self._repo.delete(product_id)
        if not deleted:
            raise EntityNotFoundError(f"Товар з ID={product_id} не знайдено для видалення.")
        logger.info("product_deleted", product_id=product_id)
