from dataclasses import dataclass
from decimal import Decimal

from store_inventory.core.exceptions import ConflictError, DomainValidationError


@dataclass(slots=True)
class Product:
    sku: str
    name: str
    category: str
    purchase_price: Decimal
    sale_price: Decimal
    stock_qty: int
    supplier_name: str
    id: int | None = None

    def __post_init__(self) -> None:
        self.sku = self.sku.strip().upper()
        self.name = self.name.strip()
        self.category = self.category.strip() or "Загальна"
        self.supplier_name = self.supplier_name.strip() or "Невідомий постачальник"

        if not self.sku:
            raise DomainValidationError("Артикул (SKU) товару не може бути порожнім.")
        if not self.name:
            raise DomainValidationError("Назва товару не може бути порожньою.")
        if self.purchase_price < Decimal("0"):
            raise DomainValidationError("Закупівельна ціна не може бути від'ємною.")
        if self.sale_price < Decimal("0"):
            raise DomainValidationError("Роздрібна ціна не може бути від'ємною.")
        if self.stock_qty < 0:
            raise DomainValidationError("Залишок товару на складі не може бути від'ємним.")

    def receive_stock(self, quantity: int, new_purchase_price: Decimal | None = None) -> None:
        if quantity < 0:
            raise DomainValidationError("Кількість надходження не може бути від'ємною.")
        if new_purchase_price is not None:
            if new_purchase_price < Decimal("0"):
                raise DomainValidationError("Нова закупівельна ціна не може бути від'ємною.")
            self.purchase_price = new_purchase_price
            # Автоматична націнка 30%, якщо роздрібна ціна стала нижчою за закупівельну
            if self.sale_price < self.purchase_price:
                self.sale_price = (self.purchase_price * Decimal("1.30")).quantize(
                    Decimal("0.01")
                )
        self.stock_qty += quantity

    def write_off(self, quantity: int) -> None:
        if quantity <= 0:
            raise DomainValidationError("Кількість для списання має бути більшою за нуль.")
        if self.stock_qty < quantity:
            raise ConflictError(
                f"Недостатньо товару '{self.name}' (SKU: {self.sku}). "
                f"Доступно: {self.stock_qty}, потрібно: {quantity}."
            )
        self.stock_qty -= quantity