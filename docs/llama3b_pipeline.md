# Пайплайн тестирования Llama-3B на корпусе статей

>  **Статус:** Эта модель не вошла в финальную версию проекта. Документация сохранена для справки.

## Быстрый старт

```bash
# 0. Установить зависимости и авторизоваться в HF
uv pip install -r pyproject.toml
huggingface-cli login

# 1. Спарсить статьи в Postgres и убедиться, что таблица заполнена
python main.py  # скачивает новости и пишет в таблицу articles
PGPASSWORD=postgres psql -h localhost -U postgres -d news -c "SELECT count(*) FROM articles;"

# 2. Прогнать Llama-3B (данные подтягиваются напрямую из БД)
python scripts/run_llama3_inference.py \
  --ids-path dataset/selected_article_ids.txt \
  --output-dir dataset/llama3 \
  --model-id meta-llama/Llama-3.2-3B-Instruct \
  --device-map auto \
  --load-in-4bit

# 3. Собрать {url -> annotation}
python scripts/build_combined_annotations.py \
  --dataset-dir dataset \
  --final-dir dataset/llama3 \
  --ids-path dataset/selected_article_ids.txt \
  --output dataset/llama3/all_annotations_by_url.json \
  --stats-path dataset/metrics/combined_annotations_llama3.json

# 4. Посчитать метрики
python scripts/measure_entity_metrics.py \
  --pred dataset/llama3/all_annotations_by_url.json \
  --gold dataset/final/all_annotations_by_url.json \
  --level all \
  --output-dir dataset/metrics
```

## Подробный пайплайн

Документ описывает полный цикл:

1. Загрузка HTML-страниц по URL из финальной разметки.
2. Подготовка текстов для Llama-3B.
3. Локальный запуск инференса и сохранение `paper_{id}.json`.
4. Сбор результатов в `{url -> annotation}`.
5. Расчёт метрик `scripts/measure_entity_metrics.py`.

> ⚠️ **Аппаратные требования:** для комфортного запуска `meta-llama/Llama-3.2-3B-Instruct`
> нужен GPU с ≥16 ГБ VRAM. При отсутствии GPU используйте 4/8-bit квантизации (`bitsandbytes`),
> либо внешний провайдер (OpenRouter, Together и т.п.), но тогда потребуется адаптировать
> `scripts/run_llama3_inference.py`.

## 0. Подготовка окружения

```bash
uv pip install -r pyproject.toml

# или стандартный pip:
pip install -e .
```

* Обязательно установите `torch` с поддержкой вашей видеокарты:
  ```bash
  pip install --upgrade torch --index-url https://download.pytorch.org/whl/cu124
  ```
* Для доступа к официальным Meta Llama весам требуется токен Hugging Face:
  ```bash
  huggingface-cli login  # или экспортируйте HF_TOKEN
  ```

## 1. Загрузка текстов статей в базу

```bash
python main.py  # в базу news будут записаны свежие статьи
```

Таблица `articles` создаётся автоматически (см. `data_parser/db_handler.py`). Для
быстрой проверки подключения используйте:

```bash
pg_isready -h localhost -p 5432 -U postgres
PGPASSWORD=postgres psql -h localhost -U postgres -d news -c "SELECT id, title FROM articles LIMIT 5;"
```

> **Важно:** переменные окружения `POSTGRES_DB/USER/PASSWORD/HOST/PORT` берутся из
> `.env`. При использовании Docker-контейнера Postgres не забудьте поднять сервис
> `docker compose up -d db` и убедиться, что порт 5432 не занят.

## 2. Запуск Llama-3B

`scripts/run_llama3_inference.py` использует `transformers` и чатовый шаблон модели.
Основные параметры:

```bash
python scripts/run_llama3_inference.py \
  --ids-path dataset/selected_article_ids.txt \
  --output-dir dataset/llama3 \
  --model-id meta-llama/Llama-3.2-3B-Instruct \
  --device-map auto \
  --dtype bfloat16 \
  --load-in-4bit \
  --max-new-tokens 1536 \
  --temperature 0.0 \
  --log-level INFO
```

Скрипт сам открывает соединение с Postgres (используя `.env`) и вытягивает
`text`, `source_name`, `category_code`, `url`, `title` из таблицы `articles`.

* Советы:
  - Для VRAM < 16 ГБ включайте `--load-in-4bit` (требуется `bitsandbytes`).
  - Если используете GGUF + `llama.cpp`, адаптируйте скрипт, оставив формат `paper_{id}.json`.
  - При ошибке парсинга JSON сырые ответы сохраняются рядом как `paper_{id}.raw.txt`.

## 3. Сбор предсказаний по URL

Используем существующий `scripts/build_combined_annotations.py`, указывая каталог
с предсказаниями через `--final-dir`.

```bash
python scripts/build_combined_annotations.py \
  --dataset-dir dataset \
  --final-dir dataset/llama3 \
  --ids-path dataset/selected_article_ids.txt \
  --output dataset/llama3/all_annotations_by_url.json \
  --stats-path dataset/metrics/combined_annotations_llama3.json \
  --log-level INFO
```

В `dataset/llama3/all_annotations_by_url.json` появится итоговый JSON `{url -> annotation}`,
совместимый со скриптом метрик.

## 4. Расчёт метрик качества

```bash
python scripts/measure_entity_metrics.py \
  --pred dataset/llama3/all_annotations_by_url.json \
  --gold dataset/final/all_annotations_by_url.json \
  --level all \
  --output-dir dataset/metrics \
  --log-level INFO
```

Результаты будут записаны в `dataset/metrics/metrics_entities_YYYYMMDD_HHMMSS.json`.
Обратите внимание на поле `common_url_count`: метрики считаются только на пересечении URL.

## 5. Что ещё полезно проверить

1. **Качество парсинга HTML.** Если отдельные сайты плохо чистятся, добавьте специализированные
   обработчики в `data_parser/html_parser.py` и соответствующие настройки в `data_parser/site_configs.py`.
2. **Детектор ошибок JSON.** Llama 3B иногда выдаёт комментарии или Markdown — контролируйте
   `.raw.txt` и, при необходимости, доработайте `extract_json_object`.
3. **Скорость инференса.** Для большого числа статей можно распараллелить запуск по процессам
   (разбить IDs и запустить скрипт несколько раз с `--limit` + `--ids-path`), чтобы эффективнее
   использовать несколько GPU.
4. **Архивирование результатов.** Финальные файлы удобно хранить в отдельном каталоге
   (`dataset/llama3`) и не смешивать с `dataset/final`, чтобы не задеть эталонные данные.

## 6. Ограничения текущего окружения

В предоставленной песочнице отключён сетевой доступ и нет GPU, поэтому скачивание HTML и
запуск Llama-3B не выполнялись. Скрипты и документация позволяют воспроизвести процесс
в полном окружении пользователя: достаточно выполнить команды из разделов 1–4 и загрузить
метрики из `dataset/metrics`.
