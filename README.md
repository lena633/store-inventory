# Складський облік невеликого магазину (Store Inventory)

Серверний веб-застосунок та REST API мовою Python для обліку товарів магазину, автоматизованого імпорту прайс-листів постачальників (CSV/XLSX) та проведення продажів із транзакційним списанням залишків.

## Архітектура та технологічний стек
- **Мова:** Python 3.11+ (сувора типізація `mypy --strict`, лінтер `ruff`)
- **Веб та API:** FastAPI + Jinja2 + Pydantic v2 (помилки у форматі RFC 9457 `application/problem+json`)
- **База даних:** PostgreSQL / SQLite (SQLAlchemy 2.0 Async + Alembic)
- **CLI та логування:** Typer, Structlog (JSON-логи)
- **Контейнеризація та CI:** Docker, Docker Compose, GitHub Actions

## Швидкий запуск локально
1. Створіть та активуйте віртуальне середовище, встановіть залежності:
   ```bash
   python -m venv .venv
   .venv\Scripts\activate
   pip install -e ".[dev]"
   ```
2. Застосуйте міграції та запустіть веб-сервер:
   ```bash
   alembic upgrade head
   uvicorn store_inventory.main:app --reload
   ```
3. Відкрийте у браузері:
   - Веб-інтерфейс складу: `http://127.0.0`
   - Каса (оформлення продажів): `http://127.0.0pos`
   - Документація OpenAPI (Swagger): `http://127.0.0docs`

## Запуск через Docker Compose (PostgreSQL + App)
```bash
cp .env.example .env
docker compose up --build
```

## CLI-команди
```bash
python -m store_inventory.cli seed
python -m store_inventory.cli import-price path/to/price.csv
python -m store_inventory.cli low-stock-report
```

## Тестування та перевірка якості
```bash
ruff check src tests alembic
mypy src tests alembic
pytest --cov=store_inventory --cov-report=term-missing --cov-fail-under=70
```
