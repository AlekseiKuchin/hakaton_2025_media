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
