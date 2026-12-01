from typing import Any


class StoreError(Exception):
    """Базовий виняток застосунку."""

    error_type: str = "https://store.local"
    title: str = "Внутрішня помилка сервера"
    status_code: int = 500

    def __init__(
        self,
        detail: str,
        *,
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(detail)
        self.detail = detail
        self.extra = extra or {}


class DomainValidationError(StoreError):
    """Порушення бізнес-інваріантів доменної моделі."""

    error_type = "https://store.local"
    title = "Помилка валідації бізнес-правил"
    status_code = 422


class EntityNotFoundError(StoreError):
    """Сутність не знайдена у сховищі."""

    error_type = "https://store.local"
    title = "Об'єкт не знайдено"
    status_code = 404


class ConflictError(StoreError):
    """Конфлікт стану (дублікат або нестача товару на складі)."""

    error_type = "https://store.local"
    title = "Конфлікт операції"
    status_code = 409


class ImportSourceError(StoreError):
    """Помилка читання або розбору файлу постачальника."""

    error_type = "https://store.local"
    title = "Помилка джерела даних"
    status_code = 400
