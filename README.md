# Finance Tracker

FastAPI + SQLAlchemy + PostgreSQL + простая веб-страница (без сборки фронтенда).

## Настройка
Нужен запущенный PostgreSQL и пустая база. Скопируйте `.env.example` в `.env`
и поправьте строку подключения:
```powershell
Copy-Item .env.example .env
```

## Запуск
```powershell
uv sync
uv run --env-file .env uvicorn app.main:app --reload
```
- Веб-интерфейс: http://127.0.0.1:8000/
- Swagger: http://127.0.0.1:8000/docs

Таблицы создаются при старте (`create_all`).

## Тесты
```powershell
uv run pytest
```
По умолчанию на SQLite в памяти. На Postgres: задайте `TEST_DATABASE_URL`
на отдельную тестовую базу (таблицы в ней пересоздаются).

## Зависимости
`uv add <пакет>` / `uv add --dev <пакет>`
