from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class ProblemDetail(BaseModel):
    type: str
    title: str
    status: int
    detail: str
    instance: str | None = None


class ProductCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sku: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=255)
    category: str = Field(..., min_length=1, max_length=100)
    purchase_price: Decimal = Field(..., ge=Decimal("0"))
    sale_price: Decimal = Field(..., gt=Decimal("0"))
    stock_qty: int = Field(default=0, ge=0)
    supplier_name: str = Field(..., min_length=1, max_length=255)


class ProductUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=255)
    category: str | None = Field(default=None, min_length=1, max_length=100)
    sale_price: Decimal | None = Field(default=None, gt=Decimal("0"))
    supplier_name: str | None = Field(default=None, min_length=1, max_length=255)


class ProductResponse(BaseModel):
    id: int
    sku: str
    name: str
    category: str
    purchase_price: Decimal
    sale_price: Decimal
    stock_qty: int
    supplier_name: str


class ProductListResponse(BaseModel):
    items: list[ProductResponse]
    total: int
    limit: int
    offset: int


class SaleLineSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: int = Field(..., gt=0)
    quantity: int = Field(..., gt=0)


class SaleCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lines: list[SaleLineSchema] = Field(..., min_length=1)


class SaleItemResponse(BaseModel):
    product_id: int
    sku: str
    product_name: str
    quantity: int
    unit_price: Decimal
    subtotal: Decimal


class SaleResponse(BaseModel):
    id: int
    idempotency_key: str
    total_amount: Decimal
    created_at: datetime
    items: list[SaleItemResponse]


class ImportReportResponse(BaseModel):
    processed: int
    created: int
    updated: int
    rejected: int
