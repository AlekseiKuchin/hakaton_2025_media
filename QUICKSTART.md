# Быстрый запуск пайплайна

## 1. Подготовка окружения

```bash
# Установка зависимостей (создаёт .venv и устанавливает пакеты)
uv sync

# Авторизация в Hugging Face (для доступа к Llama моделям)
uv run huggingface-cli login
```

## 2. Запуск БД

```bash
# БД уже запущена на порту 5433
docker compose up -d db

# Проверка подключения
docker exec psql_db pg_isready -U postgres
PGPASSWORD=postgres psql -h localhost -p 5433 -U postgres -d news -c "SELECT count(*) FROM articles;"
```

## 3. Загрузка статей в БД

```bash
uv run python main.py
```

## 4. Запуск Llama-3B инференса

```bash
export POSTGRES_PORT=5433
uv run python scripts/run_llama3_inference.py \
  --ids-path dataset/selected_article_ids.txt \
  --output-dir dataset/llama3 \
  --model-id meta-llama/Llama-3.2-3B-Instruct \
  --device-map auto \
  --load-in-4bit \
  --max-new-tokens 1536 \
  --temperature 0.0
```

## 5. Сбор аннотаций по URL

```bash
uv run python scripts/build_combined_annotations.py \
  --dataset-dir dataset \
  --final-dir dataset/llama3 \
  --ids-path dataset/selected_article_ids.txt \
  --output dataset/llama3/all_annotations_by_url.json \
  --stats-path dataset/metrics/combined_annotations_llama3.json
```

## 6. Расчёт метрик

```bash
uv run python scripts/measure_entity_metrics.py \
  --pred dataset/llama3/all_annotations_by_url.json \
  --gold dataset/final/all_annotations_by_url.json \
  --level all \
  --output-dir dataset/metrics
```

## Примечания

- **Важно**: используйте `uv run python` для запуска всех скриптов (проект требует Python 3.13+)
- БД работает на порту **5433** (из-за конфликта с локальным PostgreSQL на 5432)
- Для скриптов установите `export POSTGRES_PORT=5433` или создайте `.env` файл
- `main.py` использует хардкоженный порт 5433
- Для GPU с <16GB VRAM используйте `--load-in-4bit` или `--load-in-8bit`
- Альтернатива: активируйте виртуальное окружение `source .venv/bin/activate` и используйте `python` напрямую

