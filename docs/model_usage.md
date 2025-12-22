# Использование модели NER

## Модель из Hugging Face

Модель `gqpbar/az-ner-xlm-roberta` доступна на Hugging Face Hub: https://huggingface.co/gqpbar/az-ner-xlm-roberta

## Где упоминается модель

* `api/settings.py` - параметр `model_path` (по умолчанию локальный путь)
* `api/ner.py` - функция `extract_entities` использует `pipeline("ner", model=model_path)`
* `docker-compose.yml` - переменная окружения `MODEL_PATH`
* `env.example` - пример настройки `MODEL_PATH`

## Как скачивается модель

### Автоматическое скачивание из Hugging Face

Transformers pipeline автоматически скачивает модель из Hugging Face Hub, если указать путь модели в формате `username/model-name`:

* Установить переменную окружения: `MODEL_PATH=gqpbar/az-ner-xlm-roberta`
* При первом использовании pipeline автоматически скачает модель в кеш Hugging Face
* Кеш обычно находится в `~/.cache/huggingface/hub/`

### Использование модели из HF Hub

В файле `.env` или через переменные окружения:

```
MODEL_BACKEND=hf
MODEL_PATH=gqpbar/az-ner-xlm-roberta
```

Или в `docker-compose.yml`:

```yaml
MODEL_PATH: gqpbar/az-ner-xlm-roberta
```

### Локальная модель

По умолчанию используется локальный путь:

```
MODEL_PATH=models/xlm-roberta-ner/checkpoint-582
```

Модель должна быть предварительно обучена через `scripts/train_ner_model.py` или скачана вручную.

## Код загрузки модели

В `api/ner.py` строка 64:

```python
ner = pipeline("ner", model=model_path, aggregation_strategy="simple")
```

Параметр `model_path` может быть:
* Локальным путем: `models/xlm-roberta-ner/checkpoint-582`
* Путем из Hugging Face Hub: `gqpbar/az-ner-xlm-roberta`
* Полным путем из HF: `gqpbar/az-ner-xlm-roberta/main`

## Требования

* Установлены зависимости: `transformers`, `torch`
* Для скачивания из HF Hub нужен доступ в интернет
* При первом использовании модель скачивается автоматически (может занять время)
* Размер модели: ~1.13 GB

