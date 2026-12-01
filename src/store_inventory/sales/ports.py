from contextlib import AbstractAsyncContextManager
from typing import Protocol

from store_inventory.catalog.ports import ProductRepositoryProtocol
from store_inventory.sales.domain import Sale


class SaleRepositoryProtocol(Protocol):
    async def get_by_idempotency_key(self, idempotency_key: str) -> Sale | None: ...

    async def save(self, sale: Sale) -> Sale: ...

    async def list_sales(self, *, limit: int = 20, offset: int = 0) -> tuple[list[Sale], int]: ...


class UnitOfWorkProtocol(Protocol):
    products: ProductRepositoryProtocol
    sales: SaleRepositoryProtocol

    def begin(self) -> AbstractAsyncContextManager[None]: ...

    async def commit(self) -> None: ...

    async def rollback(self) -> None: ...
