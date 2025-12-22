# Быстрый старт

## 1. Запуск сервисов

```bash
# Запуск базы данных и API
docker compose up -d --build
```

Сервисы:
- База данных PostgreSQL: порт 5433
- API: http://localhost:8000

## 2. Проверка доступности

```bash
# Проверка всех компонентов (БД, парсер, API)
uv run python scripts/check_system.py
```

## 3. Примеры поиска в API

### Поиск по тексту

```bash
curl "http://localhost:8000/v1/news/search?q=bank&limit=5"
```

### Поиск по сущности

```bash
curl "http://localhost:8000/v1/news/search?entity=Maliyyə%20Nazirliyi"
```

### Поиск по типу сущности

```bash
curl "http://localhost:8000/v1/news/search?entity_type=ORG"
```

### Поиск по источнику

```bash
curl "http://localhost:8000/v1/news/search?source=az.trend.az&limit=10"
```

### Комбинированный поиск

```bash
curl "http://localhost:8000/v1/news/search?q=bank&entity_type=ORG&limit=5"
```

## Документация API

Swagger UI: http://localhost:8000/docs

