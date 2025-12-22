#!/bin/bash
# Скрипт для запуска скоринга на модели Qwen с контекстом 32768

export POSTGRES_PORT=5433

# Проверка доступности модели Qwen
echo "Проверка доступных моделей на сервере..."
MODELS_JSON=$(curl -s http://localhost:1337/v1/models -H "Authorization: Bearer 123123123")
MODEL_NAME=$(echo "$MODELS_JSON" | python3 -c "
import sys, json
try:
    data = json.load(sys.stdin)
    models = [m['id'] for m in data.get('data', [])]
    qwen_models = [m for m in models if 'qwen' in m.lower()]
    if qwen_models:
        print(qwen_models[0])
    else:
        print('')
        print('Доступные модели:', file=sys.stderr)
        for m in models:
            print(f'  - {m}', file=sys.stderr)
except:
    print('')
")

if [ -z "$MODEL_NAME" ]; then
    echo "❌ Ошибка: модель Qwen не найдена на сервере"
    echo ""
    echo "Доступные модели:"
    echo "$MODELS_JSON" | python3 -c "import sys, json; data = json.load(sys.stdin); [print(f\"  - {m['id']}\") for m in data.get('data', [])]"
    echo ""
    echo "Добавьте модель Qwen в Jan и повторите попытку"
    exit 1
fi

echo "✅ Найдена модель: $MODEL_NAME"
echo "📁 Результаты будут сохранены в: dataset/qwen/"
echo "🚀 Запуск скоринга..."
echo ""

uv run python scripts/run_llama3_inference.py \
  --ids-path dataset/selected_article_ids.txt \
  --output-dir dataset/qwen \
  --api-base-url http://localhost:1337 \
  --api-key 123123123 \
  --model "$MODEL_NAME" \
  --max-tokens 20000 \
  --max-text-chars 80000 \
  --build-combined \
  --temperature 0.0

if [ $? -eq 0 ]; then
    echo ""
    echo "✅ Скоринг завершён успешно!"
    echo "📊 Результаты в dataset/qwen/"
    echo "📈 Для расчёта метрик запустите:"
    echo "   uv run python scripts/measure_entity_metrics.py \\"
    echo "     --pred dataset/qwen/all_annotations_by_url.json \\"
    echo "     --gold dataset/final/all_annotations_by_url.json \\"
    echo "     --level all --output-dir dataset/metrics"
else
    echo ""
    echo "❌ Ошибка при выполнении скоринга"
    exit 1
fi

