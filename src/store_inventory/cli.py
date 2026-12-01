import asyncio
from pathlib import Path

import typer

from store_inventory.catalog.repository import SqlAlchemyProductRepository
from store_inventory.core.config import Settings
from store_inventory.core.database import Base, create_engine_and_session_factory
from store_inventory.core.seed import seed_initial_products
from store_inventory.imports.services import PriceImportService

cli_app = typer.Typer(help="CLI для керування складом магазину.")


async def _run_seed(db_url: str) -> int:
    engine, session_factory = create_engine_and_session_factory(db_url)
    try:
        if db_url.startswith("sqlite"):
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
        async with session_factory() as session:
            repo = SqlAlchemyProductRepository(session)
            created = await seed_initial_products(repo)
            await session.commit()
            return created
    finally:
        await engine.dispose()


async def _run_import(db_url: str, file_path: Path, supplier: str) -> tuple[int, int, int, int]:
    engine, session_factory = create_engine_and_session_factory(db_url)
    try:
        if db_url.startswith("sqlite"):
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
        async with session_factory() as session:
            repo = SqlAlchemyProductRepository(session)
            service = PriceImportService(repo)
            stats = await service.import_from_file(file_path, default_supplier=supplier)
            await session.commit()
            return stats.processed, stats.created, stats.updated, stats.rejected
    finally:
        await engine.dispose()


async def _run_report(db_url: str) -> list[tuple[str, str, int]]:
    engine, session_factory = create_engine_and_session_factory(db_url)
    try:
        async with session_factory() as session:
            repo = SqlAlchemyProductRepository(session)
            items, _ = await repo.list_products(limit=500, offset=0)
            return [(p.sku, p.name, p.stock_qty) for p in items if p.stock_qty <= 10]
    finally:
        await engine.dispose()


@cli_app.command("seed")
def seed_command(database_url: str | None = None) -> None:
    """Наповнити базу початковим каталогом товарів."""
    db_url = database_url or Settings().database_url.get_secret_value()
    created = asyncio.run(_run_seed(db_url))
    typer.echo(f"Seed завершено. Додано нових товарів: {created}")


@cli_app.command("import-price")
def import_price_command(
    file_path: Path,
    supplier: str = "Основний постачальник",
    database_url: str | None = None,
) -> None:
    """Імпортувати прайс-лист постачальника (.csv або .xlsx)."""
    db_url = database_url or Settings().database_url.get_secret_value()
    processed, created, updated, rejected = asyncio.run(
        _run_import(db_url, file_path, supplier)
    )
    typer.echo(
        f"Імпорт завершено: оброблено={processed}, створено={created}, "
        f"оновлено={updated}, відхилено={rejected}"
    )


@cli_app.command("low-stock-report")
def low_stock_report_command(database_url: str | None = None) -> None:
    """Сформувати звіт про товари з критично низьким залишком (<= 10 шт.)."""
    db_url = database_url or Settings().database_url.get_secret_value()
    low_items = asyncio.run(_run_report(db_url))
    if not low_items:
        typer.echo("Усі товари в достатній кількості.")
        return
    typer.echo("Товари з низьким залишком:")
    for sku, name, qty in low_items:
        typer.echo(f" - [{sku}] {name}: {qty} шт.")


if __name__ == "__main__":
    cli_app()
