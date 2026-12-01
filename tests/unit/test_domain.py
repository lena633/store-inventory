from decimal import Decimal

import pytest

from store_inventory.catalog.domain import Product
from store_inventory.core.exceptions import ConflictError, DomainValidationError
from store_inventory.sales.domain import Sale, SaleItem


def test_product_creation_normalizes_sku_and_validates() -> None:
    product = Product(
        sku="  abc-123 ",
        name="  Кава мелена 250г ",
        category="Напої",
        purchase_price=Decimal("120.00"),
        sale_price=Decimal("160.00"),
        stock_qty=10,
        supplier_name="ТОВ КаваПром",
    )
    assert product.sku == "ABC-123"
    assert product.name == "Кава мелена 250г"


def test_product_invalid_values_raise_validation_error() -> None:
    with pytest.raises(DomainValidationError):
        Product(
            sku="",
            name="Товар",
            category="Категорія",
            purchase_price=Decimal("10.00"),
            sale_price=Decimal("15.00"),
            stock_qty=5,
            supplier_name="Постачальник",
        )

    with pytest.raises(DomainValidationError):
        Product(
            sku="SKU-1",
            name="Товар",
            category="Категорія",
            purchase_price=Decimal("-5.00"),
            sale_price=Decimal("15.00"),
            stock_qty=5,
            supplier_name="Постачальник",
        )


def test_product_write_off_and_receive_stock() -> None:
    product = Product(
        sku="TEA-01",
        name="Чай зелений",
        category="Напої",
        purchase_price=Decimal("50.00"),
        sale_price=Decimal("70.00"),
        stock_qty=10,
        supplier_name="ЧайСвіт",
    )

    product.write_off(4)
    assert product.stock_qty == 6

    with pytest.raises(ConflictError):
        product.write_off(7)

    # Приход по более высокой закупочной цене должен обновить розничную цену (+30%)
    product.receive_stock(5, new_purchase_price=Decimal("100.00"))
    assert product.stock_qty == 11
    assert product.purchase_price == Decimal("100.00")
    assert product.sale_price == Decimal("130.00")


def test_sale_total_calculation_and_invariants() -> None:
    item1 = SaleItem(
        product_id=1,
        sku="TEA-01",
        product_name="Чай зелений",
        quantity=2,
        unit_price=Decimal("70.50"),
    )
    item2 = SaleItem(
        product_id=2,
        sku="COF-01",
        product_name="Кава",
        quantity=1,
        unit_price=Decimal("150.00"),
    )
    sale = Sale(idempotency_key="tx-001", items=[item1, item2])
    assert sale.total_amount == Decimal("291.00")

    with pytest.raises(DomainValidationError):
        Sale(idempotency_key="", items=[item1])

    with pytest.raises(DomainValidationError):
        Sale(idempotency_key="tx-002", items=[])