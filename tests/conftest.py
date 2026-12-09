import os

# app.database требует DATABASE_URL при импорте; сами тесты подменяют сессию (см. test_api.py)
os.environ.setdefault("DATABASE_URL", "sqlite://")
