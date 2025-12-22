# Структура базы данных

## Docker

### Конфигурация

* Два сервиса: `db` (PostgreSQL) и `api` (FastAPI)
* Образ PostgreSQL: `postgres:16.11-alpine3.23`
* Порт БД: `5433:5432` (внешний 5433, внутренний 5432)
* Данные сохраняются в `./pgdata`
* Переменные окружения: POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB (по умолчанию postgres, postgres, news)

### Запуск

* Запуск: `docker compose up -d --build`
* БД: `localhost:5433`
* API: `http://localhost:8000`
* Проверка: `docker ps --filter "name=psql_db"`
* Логи: `docker logs psql_db`
* Остановка: `docker compose down`

### Подключение к БД

* Интерактивный доступ: `docker exec -it psql_db psql -U postgres -d news`
* SQL запрос: `docker exec psql_db psql -U postgres -d news -c "SELECT COUNT(*) FROM articles;"`

## Старт сервиса

### Запуск БД

* `docker compose up -d db`
* Проверка: `pg_isready -h localhost -p 5433`
* Подключение: host=localhost, port=5433, dbname=news, user=postgres, password=postgres

### Запуск API

* Через Docker: `docker compose up -d api`
* Локально: `uv run uvicorn api.main:app --host 0.0.0.0 --port 8000`
* Переменные: POSTGRES_HOST, POSTGRES_PORT=5433, POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD, MODEL_BACKEND

### Инициализация схемы

* Схема создается автоматически при первом запуске API
* Функция `ensure_schema` в `api/db.py` создает все таблицы
* Парсер создает таблицу `articles` через `DatabaseHandler.create_table`
* Таблицы создаются с `IF NOT EXISTS`, повторный запуск безопасен

## Структура таблиц

### Таблица articles

* Хранение новостных статей
* Поля:
  * id - уникальный идентификатор
  * source_name - источник (report.az, az.trend.az, 1news.az)
  * category_code - категория (business, policy, economy, incidents)
  * url - уникальный URL статьи
  * title - заголовок
  * text - текст статьи
  * published_at - дата публикации
  * language - язык (обычно "az")
  * created_at - дата создания записи
  * updated_at - дата обновления
* Индексы: PRIMARY KEY на id, UNIQUE на url, INDEX на published_at

### Таблица entities

* Хранение уникальных сущностей (PER, ORG, LOC)
* Поля:
  * id - уникальный идентификатор
  * name - название сущности
  * entity_type - тип: PER (персона), ORG (организация), LOC (локация)
  * created_at - дата создания
* Индексы: PRIMARY KEY на id, UNIQUE на (name, entity_type), INDEX на name, INDEX на entity_type

### Таблица article_entities

* Связь статей с сущностями (many-to-many)
* Поля:
  * article_id - ссылка на статью
  * entity_id - ссылка на сущность
  * confidence - уверенность NER модели (0.0-1.0)
  * start_char - позиция начала упоминания в тексте
  * end_char - позиция конца упоминания
  * created_at - дата создания связи
* Индексы: PRIMARY KEY на (article_id, entity_id, start_char, end_char), INDEX на article_id
* Связи: FOREIGN KEY на article_id и entity_id с ON DELETE CASCADE

## Связь между таблицами БД и данными из make_dataset.md

### Источник данных для аннотаций

* Скрипт `annotate_articles.py` читает статьи из таблицы `articles`
* Класс `ArticleLoader` загружает статьи из БД или из файлов
* Подключение через переменные: POSTGRES_HOST, POSTGRES_PORT, POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD
* Флаг `--skip-db` отключает использование БД

### Маппинг полей articles на аннотации

* `articles.id` -> `annotation.article_id`
* `articles.source_name` -> `annotation.source`
* `articles.category_code` -> `annotation.category`
* `articles.url` -> `annotation.url` (ключ в `all_annotations_by_url.json`)
* `articles.title` -> `annotation.title`
* `articles.text` -> используется для извлечения сущностей, событий и рисков через LLM
* `articles.published_at` -> может использоваться в `events[].date`
* `articles.language` -> `annotation.language`

### Связь entities с аннотациями

* Таблица `entities` содержит только name и entity_type
* В аннотациях `dataset/final/paper_{id}.json` сущности содержат расширенную информацию:
  * persons: name, position, role_in_story, risk_types, evidence_sentences
  * organizations: name, org_type, country, risk_types, evidence_sentences
  * locations: name, country, evidence_sentences
* БД хранит нормализованные имена, аннотации содержат полную структурированную информацию

### Связь article_entities с аннотациями

* Таблица `article_entities` хранит позиции упоминаний (start_char, end_char)
* В аннотациях есть `evidence_sentences` - предложения из текста
* Аннотации создаются через LLM и не используют таблицу `article_entities`
* Таблица заполняется через API при обработке текста через NER

### События и риски

* Таблиц `events` и `risks` в БД нет - они хранятся только в аннотациях
* События и риски извлекаются через LLM и сохраняются в `dataset/final/paper_{id}.json`
* События: event_type, description, date, location, participants_persons, participants_organizations, related_risk_types, evidence_sentences
* Риски: risk_type, description, persons_involved, organizations_involved, events_related, evidence_sentences
* Словарь рисков: corruption_bribery, money_laundering, fraud, sanctions_fines, legal_proceedings, bankruptcy, criminal_ties, conflict_of_interest

### Поток данных от БД к аннотациям

* Парсер собирает статьи в таблицу `articles`
* Скрипт `annotate_articles.py` читает статьи и отправляет в LLM
* LLM возвращает аннотацию, сохраняется в `dataset/chatgpt/paper_{id}.json` и `dataset/gemini/paper_{id}.json`
* Скрипт `merge_annotations.py` объединяет аннотации через LLM-судью, результат в `dataset/final/paper_{id}.json`
* Скрипт `build_combined_annotations.py` собирает все в `dataset/final/all_annotations_by_url.json` с ключом по URL

### Обратный поток данных от API к БД

* API `/v1/process-text` принимает текст и сохраняет в таблицу `articles`
* API извлекает сущности через NER и сохраняет в `entities` и `article_entities`
* Сущности извлекаются в упрощенном виде (только name и entity_type)
* API не извлекает события и риски - это делается только через LLM
* Данные из API используются для поиска через `/v1/news/search`
