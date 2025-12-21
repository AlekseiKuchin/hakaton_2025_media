## Хакатон - Создание системы автоматического мониторинга азербайджанских СМИ для выявления рисков компаний и персон.

### API (FastAPI)

В репозитории добавлен REST API, который:
- принимает новый текст и (опционально) сохраняет его в Postgres;
- извлекает сущности (PER/ORG/LOC) через NER backend (пока можно в режиме `mock`);
- ищет статьи по тексту и/или по сущностям.

#### Запуск через Docker Compose

1) (Опционально) создай файл окружения (можно начать с шаблона):

```bash
cp env.example .env
```

2) Подними сервисы:

```bash
docker compose up -d --build
```

3) Открой Swagger:
- `http://localhost:8000/docs`

#### Запуск без Docker (локально, через uv)

```bash
uv run uvicorn api.main:app --host 0.0.0.0 --port 8000
```

#### Эндпоинты

- `GET /health` — healthcheck
- `POST /v1/process-text` — обработка нового текста (store=true по умолчанию)
- `GET /v1/news/search` — поиск по базе (q/entity/entity_type/source/date_from/date_to/limit/offset)

Пример запроса:

```bash
curl -X POST "http://localhost:8000/v1/process-text" \
  -H "Content-Type: application/json" \
  -d '{"text":"Prezident İlham Əliyev Bakıda görüş keçirdi.","store":true}'
```

Пример поиска:

```bash
curl "http://localhost:8000/v1/news/search?q=bank&limit=5"
```

#### Включение реальной NER модели

По умолчанию в Docker стоит `MODEL_BACKEND=mock` (возвращает пустые сущности).
Чтобы включить HuggingFace inference, нужно:
- поставить зависимости `transformers` + `torch`;
- положить модель в путь `MODEL_PATH`;
- выставить `MODEL_BACKEND=hf`.


### Быстрый запуск:
git clone  
cd hakaton_2025  
Установить uv: pip install uv  
uv init  
uv sync  


### Структура проекта:

├── data_parser  
│   ├── crawler.py - краулинг и подключение других классов.  
│   ├── db_handler.py - взаимодействие с бд.  
│   ├── html_parser.py - парсинг html.  
│   ├── __init__.py  
├── docker-compose.yml - compose файл для запуска проекта (docker compose up -d).  
├── main.py - главный файл для запуска.  
├── models - сохраненные модели.  
├── pyproject.toml - главный файл конфигурации.  
├── README.md  
├── ruff.toml - файл конфигурации для ruff.  
├── scripts  
├── src  
└── uv.lock - файл для фиксации окружения.  

# AZ NER - Named Entity Recognition для азербайджанского языка

Модель извлечения сущностей (PER, ORG, LOC) из азербайджанских текстов.

## Лучшая модель

**xlm-roberta-base (fine-tuned)** - F1: 65.73%

## Установка

```bash
pip install transformers datasets seqeval torch
```

## Обучение модели

```bash
# Подготовить данные (если еще не готовы)
python scripts/convert_to_bio.py
python scripts/create_splits.py

# Обучить модель (~8 минут на CPU)
python scripts/train_ner_model.py
```

Модель сохранится в `models/xlm-roberta-ner/checkpoint-582`

## Тестирование

```bash
python scripts/test_ner_model.py
```

## Использование

```python
from transformers import pipeline

ner = pipeline("ner", model="models/xlm-roberta-ner/checkpoint-582", aggregation_strategy="simple")

text = "Prezident İlham Əliyev Bakıda görüş keçirdi."
entities = ner(text)

for entity in entities:
    print(f"{entity['word']}: {entity['entity_group']} ({entity['score']:.2f})")
```

## Результаты

См. `RESULTS.md` для сравнения всех моделей.
