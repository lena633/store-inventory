from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path

import openpyxl
import pytest

from store_inventory.catalog.domain import Product
from store_inventory.catalog.ports import ProductRepositoryProtocol
from store_inventory.core.exceptions import ConflictError, EntityNotFoundError
from store_inventory.imports.pipeline import ImportStats, lazy_parse_supplier_price
from store_inventory.imports.services import PriceImportService
from store_inventory.sales.domain import Sale
from store_inventory.sales.ports import SaleRepositoryProtocol
from store_inventory.sales.services import SaleLineRequest, SalesService


class FakeProductRepo:
    def __init__(self) -> None:
        self._items: dict[int, Product] = {}
        self._next_id = 1

    async def get_by_id(self, product_id: int) -> Product | None:
        return self._items.get(product_id)

    async def get_by_sku(self, sku: str) -> Product | None:
        for p in self._items.values():
            if p.sku == sku:
                return p
        return None

    async def get_many_by_ids_for_update(self, product_ids: list[int]) -> list[Product]:
        return [self._items[pid] for pid in product_ids if pid in self._items]

    async def list_products(
        self,
        *,
        search: str | None = None,
        category: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Product], int]:
        items = list(self._items.values())
        return items[offset : offset + limit], len(items)

    async def save(self, product: Product) -> Product:
        if product.id is None:
            product.id = self._next_id
            self._next_id += 1
        self._items[product.id] = product
        return product

    async def delete(self, product_id: int) -> bool:
        return self._items.pop(product_id, None) is not None


class FakeSaleRepo:
    def __init__(self) -> None:
        self._sales: dict[str, Sale] = {}
        self._next_id = 1

    async def get_by_idempotency_key(self, idempotency_key: str) -> Sale | None:
        return self._sales.get(idempotency_key)

    async def save(self, sale: Sale) -> Sale:
        if sale.id is None:
            sale.id = self._next_id
            self._next_id += 1
        self._sales[sale.idempotency_key] = sale
        return sale

    async def list_sales(self, *, limit: int = 20, offset: int = 0) -> tuple[list[Sale], int]:
        items = list(self._sales.values())
        return items[offset : offset + limit], len(items)


class FakeUnitOfWork:
    def __init__(self, products: ProductRepositoryProtocol, sales: SaleRepositoryProtocol) -> None:
        self.products: ProductRepositoryProtocol = products
        self.sales: SaleRepositoryProtocol = sales
        self.committed = False

    @asynccontextmanager
    async def begin(self) -> AsyncIterator[None]:
        yield

    async def commit(self) -> None:
        self.committed = True

    async def rollback(self) -> None:
        self.committed = False


def test_lazy_parse_csv_skips_invalid_rows(tmp_path: Path) -> None:
    csv_file = tmp_path / "price.csv"
    csv_file.write_text(
        "sku,name,category,purchase_price,quantity,supplier\n"
        "MILK-1,Молоко 2.5%,Молочні,32.50,20,Ферма\n"
        ",Помилковий рядок без SKU,Молочні,10.00,5,Ферма\n"
        "BREAD-1,Хліб житній,Випічка,-5.00,10,Пекарня\n"
        "EGGS-10,Яйця С1,Бакалія,45.00,15,Птахофабрика\n",
        encoding="utf-8",
    )

    stats = ImportStats()
    rows = list(lazy_parse_supplier_price(csv_file, "За замовчуванням", stats))

    assert len(rows) == 2
    first, second = rows
    assert first.sku == "MILK-1"
    assert second.sku == "EGGS-10"
    assert stats.rejected == 2
    assert len(stats.errors) == 2


@pytest.mark.asyncio
async def test_import_from_xlsx_creates_and_updates_products(tmp_path: Path) -> None:
    xlsx_file = tmp_path / "supplier.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["sku", "name", "category", "purchase_price", "quantity", "supplier"])
    ws.append(["SUGAR-1", "Цукор 1кг", "Бакалія", 25.00, 50, "АгроТрейд"])
    ws.append(["SUGAR-1", "Цукор 1кг", "Бакалія", 30.00, 20, "АгроТрейд"])
    wb.save(xlsx_file)
    wb.close()

    repo = FakeProductRepo()
    service = PriceImportService(repo)
    stats = await service.import_from_file(xlsx_file)

    assert stats.processed == 2
    assert stats.created == 1
    assert stats.updated == 1
    assert stats.rejected == 0

    saved = await repo.get_by_sku("SUGAR-1")
    assert saved is not None
    assert saved.stock_qty == 70
    assert saved.purchase_price == Decimal("30.00")


@pytest.mark.asyncio
async def test_sales_service_write_off_and_idempotency() -> None:
    products = FakeProductRepo()
    sales = FakeSaleRepo()
    p1 = await products.save(
        Product(
            sku="JUICE-1",
            name="Сік яблучний",
            category="Напої",
            purchase_price=Decimal("30.00"),
            sale_price=Decimal("45.00"),
            stock_qty=10,
            supplier_name="Садок",
        )
    )
    assert p1.id is not None

    uow = FakeUnitOfWork(products, sales)
    service = SalesService(uow)

    sale1 = await service.process_sale(
        idempotency_key="order-100",
        lines=[SaleLineRequest(product_id=p1.id, quantity=3)],
    )
    assert sale1.total_amount == Decimal("135.00")
    assert (await products.get_by_id(p1.id)).stock_qty == 7  # type: ignore[union-attr]

    sale2 = await service.process_sale(
        idempotency_key="order-100",
        lines=[SaleLineRequest(product_id=p1.id, quantity=3)],
    )
    assert sale2.id == sale1.id
    assert (await products.get_by_id(p1.id)).stock_qty == 7  # type: ignore[union-attr]

    with pytest.raises(ConflictError):
        await service.process_sale(
            idempotency_key="order-101",
            lines=[SaleLineRequest(product_id=p1.id, quantity=8)],
        )

    with pytest.raises(EntityNotFoundError):
        await service.process_sale(
            idempotency_key="order-102",
            lines=[SaleLineRequest(product_id=999, quantity=1)],
        )
