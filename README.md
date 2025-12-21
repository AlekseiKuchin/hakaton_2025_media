<<<<<<< HEAD
## Хакатон - Создание системы автоматического мониторинга азербайджанских СМИ для выявления рисков компаний и персон.


### Быстрый запуск:
git clone git@github.com:AlekseiKuchin/hakaton_2025_media.git  
cd hakaton_2025  
Установить uv: pip install uv  
uv sync  
docker compose up -d  

В файле main.py указать количество страниц и категорию новостей в аргументе category. Допустимые значения:  
 - "business"  # Бизнес  
 - "policy" # Политика  
 - "economy" # Экономика  
 - "incidents" # Происшествия  

и запустить uv run python main.py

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
=======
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
>>>>>>> origin/model
