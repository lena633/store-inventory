from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal

from store_inventory.core.exceptions import DomainValidationError


@dataclass(slots=True)
class SaleItem:
    product_id: int
    sku: str
    product_name: str
    quantity: int
    unit_price: Decimal

    def __post_init__(self) -> None:
        if self.quantity <= 0:
            raise DomainValidationError("Кількість позиції в чеку має бути більшою за нуль.")
        if self.unit_price < Decimal("0"):
            raise DomainValidationError("Ціна продажу не може бути від'ємною.")

    @property
    def subtotal(self) -> Decimal:
        return (self.unit_price * self.quantity).quantize(Decimal("0.01"))


@dataclass(slots=True)
class Sale:
    idempotency_key: str
    items: list[SaleItem] = field(default_factory=list)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    id: int | None = None

    def __post_init__(self) -> None:
        self.idempotency_key = self.idempotency_key.strip()
        if not self.idempotency_key:
            raise DomainValidationError("Ключ ідемпотентності продажу є обов'язковим.")
        if not self.items:
            raise DomainValidationError("Продаж повинен містити хоча б одну позицію.")

    @property
    def total_amount(self) -> Decimal:
        total = sum((item.subtotal for item in self.items), Decimal("0.00"))
        return total.quantize(Decimal("0.01"))
