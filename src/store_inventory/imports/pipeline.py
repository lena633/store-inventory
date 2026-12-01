import csv
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import openpyxl
import structlog

from store_inventory.core.exceptions import ImportSourceError

logger = structlog.get_logger(__name__)


@dataclass(slots=True, frozen=True)
class SupplierPriceRow:
    sku: str
    name: str
    category: str
    purchase_price: Decimal
    quantity: int
    supplier_name: str


@dataclass(slots=True)
class ImportStats:
    processed: int = 0
    created: int = 0
    updated: int = 0
    rejected: int = 0
    errors: list[str] = field(default_factory=list)


def _iter_raw_rows(file_path: Path, max_retries: int = 3) -> Iterator[dict[str, Any]]:
    """Ледаче читання рядків із CSV або XLSX із повторними спробами при тимчасових помилках."""
    attempt = 0
    while True:
        try:
            if not file_path.exists():
                raise ImportSourceError(f"Файл прайс-листа не знайдено: {file_path}")

            suffix = file_path.suffix.lower()
            if suffix == ".csv":
                with file_path.open("r", encoding="utf-8-sig", newline="") as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        yield dict(row)
                return

            if suffix == ".xlsx":
                wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
                try:
                    sheet = wb.active
                    if sheet is None:
                        raise ImportSourceError("XLSX файл не містить активного аркуша.")
                    rows_iter = sheet.iter_rows(values_only=True)
                    headers_raw = next(rows_iter, None)
                    if headers_raw is None:
                        return
                    headers = [str(h).strip() if h is not None else "" for h in headers_raw]
                    for values in rows_iter:
                        yield dict(zip(headers, values, strict=False))
                finally:
                    wb.close()
                return

            raise ImportSourceError(
                f"Непідтримуваний формат файлу: {suffix}. Очікується CSV або XLSX."
            )

        except ImportSourceError:
            raise
        except OSError as exc:
            attempt += 1
            if attempt >= max_retries:
                raise ImportSourceError(
                    f"Не вдалося прочитати файл після {max_retries} спроб: {exc}"
                ) from exc
            pause = 0.2 * (2 ** (attempt - 1))
            logger.warning("file_read_retry", attempt=attempt, pause_sec=pause, error=str(exc))
            time.sleep(pause)


def lazy_parse_supplier_price(
    file_path: Path,
    default_supplier: str,
    stats: ImportStats,
) -> Iterator[SupplierPriceRow]:
    """Конвеєрний генератор: валідує та нормалізує записи по одному без завантаження всього файлу."""
    for line_num, raw in enumerate(_iter_raw_rows(file_path), start=2):
        try:
            sku = str(raw.get("sku") or "").strip().upper()
            name = str(raw.get("name") or "").strip()
            category = str(raw.get("category") or "Загальна").strip() or "Загальна"
            supplier = str(raw.get("supplier") or default_supplier).strip() or default_supplier

            price_raw = str(raw.get("purchase_price") or "").strip().replace(",", ".")
            qty_raw = str(raw.get("quantity") or "").strip()

            if not sku or not name:
                raise ValueError("Відсутній обов'язковий артикул (sku) або назва (name).")

            purchase_price = Decimal(price_raw)
            quantity = int(float(qty_raw))

            if purchase_price < Decimal("0") or quantity < 0:
                raise ValueError("Ціна та кількість не можуть бути від'ємними.")

            yield SupplierPriceRow(
                sku=sku,
                name=name,
                category=category,
                purchase_price=purchase_price.quantize(Decimal("0.01")),
                quantity=quantity,
                supplier_name=supplier,
            )
        except (ValueError, InvalidOperation, TypeError) as exc:
            stats.rejected += 1
            if len(stats.errors) < 50:
                stats.errors.append(f"Рядок {line_num}: {exc}")
            logger.warning("import_row_rejected", line=line_num, reason=str(exc))
