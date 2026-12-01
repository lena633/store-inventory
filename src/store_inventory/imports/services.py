from decimal import Decimal
from pathlib import Path

import structlog

from store_inventory.catalog.domain import Product
from store_inventory.catalog.ports import ProductRepositoryProtocol
from store_inventory.imports.pipeline import ImportStats, lazy_parse_supplier_price

logger = structlog.get_logger(__name__)


class PriceImportService:
    def __init__(self, product_repo: ProductRepositoryProtocol) -> None:
        self._product_repo = product_repo

    async def import_from_file(
        self,
        file_path: Path,
        default_supplier: str = "Основний постачальник",
    ) -> ImportStats:
        stats = ImportStats()
        logger.info("price_import_started", file=str(file_path))

        for row in lazy_parse_supplier_price(file_path, default_supplier, stats):
            existing = await self._product_repo.get_by_sku(row.sku)
            if existing is None:
                sale_price = (row.purchase_price * Decimal("1.30")).quantize(Decimal("0.01"))
                new_product = Product(
                    sku=row.sku,
                    name=row.name,
                    category=row.category,
                    purchase_price=row.purchase_price,
                    sale_price=sale_price,
                    stock_qty=row.quantity,
                    supplier_name=row.supplier_name,
                )
                await self._product_repo.save(new_product)
                stats.created += 1
            else:
                existing.name = row.name
                existing.category = row.category
                existing.supplier_name = row.supplier_name
                existing.receive_stock(row.quantity, new_purchase_price=row.purchase_price)
                await self._product_repo.save(existing)
                stats.updated += 1

            stats.processed += 1

        logger.info(
            "price_import_finished",
            processed=stats.processed,
            created=stats.created,
            updated=stats.updated,
            rejected=stats.rejected,
        )
        return stats
