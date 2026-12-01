from typing import Protocol

from store_inventory.catalog.domain import Product


class ProductRepositoryProtocol(Protocol):
    async def get_by_id(self, product_id: int) -> Product | None: ...

    async def get_by_sku(self, sku: str) -> Product | None: ...

    async def get_many_by_ids_for_update(self, product_ids: list[int]) -> list[Product]: ...

    async def list_products(
        self,
        *,
        search: str | None = None,
        category: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Product], int]: ...

    async def save(self, product: Product) -> Product: ...

    async def delete(self, product_id: int) -> bool: ...
