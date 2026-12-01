import asyncio
import tempfile
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Annotated
from urllib.parse import quote_plus

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from store_inventory.api.dependencies import (
    get_catalog_service,
    get_import_service,
    get_sales_service,
)
from store_inventory.catalog.services import CatalogService
from store_inventory.core.exceptions import StoreError
from store_inventory.imports.services import PriceImportService
from store_inventory.sales.services import SaleLineRequest, SalesService

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

web_router = APIRouter(include_in_schema=False)


@web_router.get("/", response_class=HTMLResponse)
async def catalog_page(
    request: Request,
    service: Annotated[CatalogService, Depends(get_catalog_service)],
    search: str | None = Query(default=None),
    category: str | None = Query(default=None),
    success: str | None = Query(default=None),
    error: str | None = Query(default=None),
) -> HTMLResponse:
    products, total = await service.list_products(
        search=search or None,
        category=category or None,
        limit=100,
        offset=0,
    )
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "active_page": "catalog",
            "products": products,
            "total": total,
            "search": search,
            "category": category,
            "flash_success": success,
            "flash_error": error,
        },
    )


@web_router.post("/web/products")
async def web_create_product(
    service: Annotated[CatalogService, Depends(get_catalog_service)],
    sku: Annotated[str, Form()],
    name: Annotated[str, Form()],
    category: Annotated[str, Form()],
    purchase_price: Annotated[Decimal, Form()],
    sale_price: Annotated[Decimal, Form()],
    stock_qty: Annotated[int, Form()],
    supplier_name: Annotated[str, Form()],
) -> RedirectResponse:
    try:
        created = await service.create_product(
            sku=sku,
            name=name,
            category=category,
            purchase_price=purchase_price,
            sale_price=sale_price,
            stock_qty=stock_qty,
            supplier_name=supplier_name,
        )
        msg = quote_plus(f"Товар '{created.name}' ({created.sku}) успішно додано до каталогу.")
        return RedirectResponse(url=f"/?success={msg}", status_code=303)
    except StoreError as exc:
        msg = quote_plus(exc.detail)
        return RedirectResponse(url=f"/?error={msg}", status_code=303)


@web_router.post("/web/imports")
async def web_import_prices(
    service: Annotated[PriceImportService, Depends(get_import_service)],
    file: Annotated[UploadFile, File()],
    default_supplier: Annotated[str, Form()] = "Основний постачальник",
) -> RedirectResponse:
    filename = file.filename or "price.csv"
    suffix = Path(filename).suffix.lower()
    if suffix not in {".csv", ".xlsx"}:
        msg = quote_plus("Підтримуються лише файли .csv та .xlsx")
        return RedirectResponse(url=f"/?error={msg}", status_code=303)

    content = await file.read()
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)

    try:
        stats = await service.import_from_file(tmp_path, default_supplier=default_supplier)
        msg = quote_plus(
            f"Імпорт завершено: оброблено {stats.processed}, створено {stats.created}, "
            f"оновлено {stats.updated}, відхилено {stats.rejected}."
        )
        return RedirectResponse(url=f"/?success={msg}", status_code=303)
    except StoreError as exc:
        msg = quote_plus(exc.detail)
        return RedirectResponse(url=f"/?error={msg}", status_code=303)
    finally:
        await asyncio.to_thread(tmp_path.unlink, True)


@web_router.get("/pos", response_class=HTMLResponse)
async def pos_page(
    request: Request,
    service: Annotated[CatalogService, Depends(get_catalog_service)],
    success: str | None = Query(default=None),
    error: str | None = Query(default=None),
) -> HTMLResponse:
    products, _ = await service.list_products(limit=100, offset=0)
    return templates.TemplateResponse(
        request=request,
        name="pos.html",
        context={
            "active_page": "pos",
            "products": products,
            "idempotency_key": str(uuid.uuid4()),
            "receipt": None,
            "flash_success": success,
            "flash_error": error,
        },
    )


@web_router.post("/web/sales", response_class=HTMLResponse)
async def web_register_sale(
    request: Request,
    sales_service: Annotated[SalesService, Depends(get_sales_service)],
    catalog_service: Annotated[CatalogService, Depends(get_catalog_service)],
    idempotency_key: Annotated[str, Form()],
    product_id: Annotated[int, Form()],
    quantity: Annotated[int, Form()],
) -> HTMLResponse:
    receipt = None
    flash_success = None
    flash_error = None
    try:
        receipt = await sales_service.process_sale(
            idempotency_key=idempotency_key,
            lines=[SaleLineRequest(product_id=product_id, quantity=quantity)],
        )
        flash_success = (
            f"Продаж успішно проведено! Чек №{receipt.id} на суму {receipt.total_amount:.2f} грн."
        )
    except StoreError as exc:
        flash_error = exc.detail

    products, _ = await catalog_service.list_products(limit=100, offset=0)
    return templates.TemplateResponse(
        request=request,
        name="pos.html",
        context={
            "active_page": "pos",
            "products": products,
            "idempotency_key": str(uuid.uuid4()),
            "receipt": receipt,
            "flash_success": flash_success,
            "flash_error": flash_error,
        },
    )
