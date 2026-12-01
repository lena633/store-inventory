import asyncio
import tempfile
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, UploadFile, status

from store_inventory.api.dependencies import (
    get_catalog_service,
    get_import_service,
    get_sales_service,
)
from store_inventory.api.schemas import (
    ImportReportResponse,
    ProductCreateRequest,
    ProductListResponse,
    ProductResponse,
    ProductUpdateRequest,
    SaleCreateRequest,
    SaleItemResponse,
    SaleResponse,
)
from store_inventory.catalog.domain import Product
from store_inventory.catalog.services import CatalogService
from store_inventory.imports.services import PriceImportService
from store_inventory.sales.domain import Sale
from store_inventory.sales.services import SaleLineRequest, SalesService

router = APIRouter()


def _to_product_response(product: Product) -> ProductResponse:
    assert product.id is not None
    return ProductResponse(
        id=product.id,
        sku=product.sku,
        name=product.name,
        category=product.category,
        purchase_price=product.purchase_price,
        sale_price=product.sale_price,
        stock_qty=product.stock_qty,
        supplier_name=product.supplier_name,
    )


def _to_sale_response(sale: Sale) -> SaleResponse:
    assert sale.id is not None
    return SaleResponse(
        id=sale.id,
        idempotency_key=sale.idempotency_key,
        total_amount=sale.total_amount,
        created_at=sale.created_at,
        items=[
            SaleItemResponse(
                product_id=item.product_id,
                sku=item.sku,
                product_name=item.product_name,
                quantity=item.quantity,
                unit_price=item.unit_price,
                subtotal=item.subtotal,
            )
            for item in sale.items
        ],
    )


@router.get("/health", tags=["System"])
async def healthcheck() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/api/v1/products", response_model=ProductListResponse, tags=["Catalog"])
async def list_products(
    service: Annotated[CatalogService, Depends(get_catalog_service)],
    search: str | None = Query(default=None, max_length=100),
    category: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> ProductListResponse:
    items, total = await service.list_products(
        search=search, category=category, limit=limit, offset=offset
    )
    return ProductListResponse(
        items=[_to_product_response(p) for p in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/api/v1/products",
    response_model=ProductResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Catalog"],
)
async def create_product(
    payload: ProductCreateRequest,
    service: Annotated[CatalogService, Depends(get_catalog_service)],
) -> ProductResponse:
    created = await service.create_product(
        sku=payload.sku,
        name=payload.name,
        category=payload.category,
        purchase_price=payload.purchase_price,
        sale_price=payload.sale_price,
        stock_qty=payload.stock_qty,
        supplier_name=payload.supplier_name,
    )
    return _to_product_response(created)


@router.get("/api/v1/products/{product_id}", response_model=ProductResponse, tags=["Catalog"])
async def get_product(
    product_id: int,
    service: Annotated[CatalogService, Depends(get_catalog_service)],
) -> ProductResponse:
    product = await service.get_product(product_id)
    return _to_product_response(product)


@router.patch("/api/v1/products/{product_id}", response_model=ProductResponse, tags=["Catalog"])
async def update_product(
    product_id: int,
    payload: ProductUpdateRequest,
    service: Annotated[CatalogService, Depends(get_catalog_service)],
) -> ProductResponse:
    updated = await service.update_product(
        product_id,
        name=payload.name,
        category=payload.category,
        sale_price=payload.sale_price,
        supplier_name=payload.supplier_name,
    )
    return _to_product_response(updated)


@router.delete(
    "/api/v1/products/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Catalog"],
)
async def delete_product(
    product_id: int,
    service: Annotated[CatalogService, Depends(get_catalog_service)],
) -> None:
    await service.delete_product(product_id)


@router.post("/api/v1/imports/prices", response_model=ImportReportResponse, tags=["Imports"])
async def upload_supplier_price(
    service: Annotated[PriceImportService, Depends(get_import_service)],
    file: Annotated[UploadFile, File()],
    default_supplier: Annotated[str, Form()] = "Основний постачальник",
) -> ImportReportResponse:
    filename = file.filename or "price.csv"
    suffix = Path(filename).suffix.lower()
    if suffix not in {".csv", ".xlsx"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Підтримуються лише файли форматів .csv та .xlsx",
        )

    content = await file.read()
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)

    try:
        stats = await service.import_from_file(tmp_path, default_supplier=default_supplier)
    finally:
        await asyncio.to_thread(tmp_path.unlink, True)

    return ImportReportResponse(
        processed=stats.processed,
        created=stats.created,
        updated=stats.updated,
        rejected=stats.rejected,
    )


@router.post(
    "/api/v1/sales",
    response_model=SaleResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Sales"],
)
async def register_sale(
    payload: SaleCreateRequest,
    service: Annotated[SalesService, Depends(get_sales_service)],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128)],
) -> SaleResponse:
    sale = await service.process_sale(
        idempotency_key=idempotency_key,
        lines=[
            SaleLineRequest(product_id=line.product_id, quantity=line.quantity)
            for line in payload.lines
        ],
    )
    return _to_sale_response(sale)
