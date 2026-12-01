from dataclasses import dataclass

import structlog

from store_inventory.core.exceptions import DomainValidationError, EntityNotFoundError
from store_inventory.sales.domain import Sale, SaleItem
from store_inventory.sales.ports import UnitOfWorkProtocol

logger = structlog.get_logger(__name__)


@dataclass(slots=True, frozen=True)
class SaleLineRequest:
    product_id: int
    quantity: int


class SalesService:
    def __init__(self, uow: UnitOfWorkProtocol) -> None:
        self._uow = uow

    async def process_sale(
        self,
        *,
        idempotency_key: str,
        lines: list[SaleLineRequest],
    ) -> Sale:
        key = idempotency_key.strip()
        if not key:
            raise DomainValidationError("Ключ ідемпотентності (Idempotency-Key) є обов'язковим.")
        if not lines:
            raise DomainValidationError("Чек не може бути порожнім.")

        merged_quantities: dict[int, int] = {}
        for line in lines:
            if line.quantity <= 0:
                raise DomainValidationError("Кількість товару для продажу має бути більшою за нуль.")
            merged_quantities[line.product_id] = (
                merged_quantities.get(line.product_id, 0) + line.quantity
            )

        async with self._uow.begin():
            existing_sale = await self._uow.sales.get_by_idempotency_key(key)
            if existing_sale is not None:
                logger.info("sale_idempotent_replay", idempotency_key=key, sale_id=existing_sale.id)
                return existing_sale

            sorted_ids = sorted(merged_quantities.keys())
            products = await self._uow.products.get_many_by_ids_for_update(sorted_ids)
            products_by_id = {p.id: p for p in products if p.id is not None}

            sale_items: list[SaleItem] = []
            for pid in sorted_ids:
                product = products_by_id.get(pid)
                if product is None:
                    raise EntityNotFoundError(f"Товар з ID={pid} не знайдено на складі.")

                qty = merged_quantities[pid]
                product.write_off(qty)
                await self._uow.products.save(product)

                sale_items.append(
                    SaleItem(
                        product_id=pid,
                        sku=product.sku,
                        product_name=product.name,
                        quantity=qty,
                        unit_price=product.sale_price,
                    )
                )

            sale = Sale(idempotency_key=key, items=sale_items)
            saved_sale = await self._uow.sales.save(sale)
            await self._uow.commit()

        logger.info(
            "sale_completed",
            sale_id=saved_sale.id,
            idempotency_key=key,
            total_amount=str(saved_sale.total_amount),
        )
        return saved_sale
