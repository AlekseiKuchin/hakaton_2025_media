# 1. Главный артефакт: финальный файл разметки

## 1.1. Финальный датасет

**Финальный файл разметки**, с которым дальше считаются метрики и строятся анализы:

```text
dataset/final/all_annotations_by_url.json
```

Это **один JSON-объект верхнего уровня**, где:

* ключ — `url` статьи (строка),
* значение — полная аннотация статьи по фиксированной схеме (см. ниже).

Файл формируется скриптом `build_combined_annotations.py` из индивидуальных файлов
`dataset/final/paper_{article_id}.json`.

Пример верхнего уровня:

```json
{
  "https://1news.az/az/news/20251202044905716-...": {
    "article_id": 141,
    "language": "az",
    "source": "1news.az",
    "category": "incidents",
    "url": "https://1news.az/az/news/20251202044905716-...",
    "title": "Bakıda narkokuryerlikdə şübhəli bilinən şəxs saxlanılıb - VİDEO",
    "entities": { ... },
    "events": [ ... ],
    "risks": [ ... ]
  },
  "https://report.az/...": { ... }
}
```

## 1.2. Единичная аннотация статьи

Индивидуальная аннотация одной статьи хранится в файле:

```text
dataset/final/paper_{article_id}.json
```

и полностью соответствует схеме, заданной в `SYSTEM_PROMPT` скрипта `annotate_articles.py`.

### 1.2.1. Общий вид

```json
{
  "article_id": 141,
  "language": "az",
  "source": "1news.az",
  "category": "incidents",
  "url": "https://1news.az/az/news/20251202044905716-...",
  "title": "Bakıda narkokuryerlikdə şübhəli bilinən şəxs saxlanılıb - VİDEO",

  "entities": {
    "persons": [ ... ],
    "organizations": [ ... ],
    "locations": [ ... ]
  },

  "events": [ ... ],
  "risks": [ ... ]
}
```

Жёсткие правила из системного промпта: 

* Все **ключи** — на английском.
* Все **свободные текстовые значения** (описания, роли, предложения, названия стран и т.п.) — на **азербайджанском**.
* `language` всегда `"az"`.
* Если для раздела нет данных, используется **пустой список** (`[]`), а не `null`.

### 1.2.2. Верхний уровень

* `article_id: int` — числовой ID статьи (берётся из БД или файлового имени).
* `language: "az"` — фиксированный язык корпуса.
* `source: string | null` — название/домен источника (`1news.az`, `report.az` и т.п.).
* `category: string | null` — рубрика/категория источника (`incidents`, …).
* `url: string | null` — полный URL статьи (используется как ключ в финальном файле).
* `title: string | null` — заголовок статьи.

### 1.2.3. Блок `entities`

```json
"entities": {
  "persons": [
    {
      "name": "Elvin Əliyev",
      "position": null,
      "role_in_story": "şübhəli şəxs",
      "risk_types": ["legal_proceedings"],
      "evidence_sentences": [
        "Bakının Nəsimi rayonunda narkokuryerlikdə şübhəli bilinən 38 yaşlı Elvin Əliyevdən 13 kiloqram narkotik aşkarlanıb."
      ]
    }
  ],
  "organizations": [
    {
      "name": "Daxili İşlər Nazirliyi",
      "org_type": "dövlət qurumu",
      "country": "Azərbaycan",
      "risk_types": [],
      "evidence_sentences": [
        "Bu barədə 1news.az-a Daxili İşlər Nazirliyindən məlumat verilib."
      ]
    }
  ],
  "locations": [
    {
      "name": "Bakı, Nəsimi rayonu",
      "country": "Azərbaycan",
      "evidence_sentences": [
        "Bakının Nəsimi rayonunda narkokuryerlikdə şübhəli bilinən 38 yaşlı Elvin Əliyevdən 13 kiloqram narkotik aşkarlanıb."
      ]
    }
  ]
}
```

* `persons[*].name: string` — ФИО/имя.

* `persons[*].position: string | null` — должность/официальный статус, если есть.

* `persons[*].role_in_story: string | null` — роль именно в этой статье.

* `persons[*].risk_types: string[]` — коды рисков, связанных с этим лицом.

* `persons[*].evidence_sentences: string[]` — фрагменты статьи, строго из текста.

* `organizations[*].name: string` — организация.

* `organizations[*].org_type: string | null` — тип (министерство, банк и т.п.).

* `organizations[*].country: string | null`.

* `organizations[*].risk_types: string[]`.

* `organizations[*].evidence_sentences: string[]`.

* `locations[*].name: string` — топоним или комбинация (город + район).

* `locations[*].country: string | null`.

* `locations[*].evidence_sentences: string[]`.

### 1.2.4. `events`

```json
"events": [
  {
    "event_type": "arrest",
    "description": "Narkokuryerlikdə şübhəli şəxsin saxlanılması.",
    "date": "2025-12-02",
    "location": "Bakı, Nəsimi rayonu",
    "participants_persons": ["Elvin Əliyev"],
    "participants_organizations": ["Daxili İşlər Nazirliyi"],
    "related_risk_types": ["legal_proceedings"],
    "evidence_sentences": [
      "Bakının Nəsimi rayonunda narkokuryerlikdə şübhəli bilinən 38 yaşlı Elvin Əliyevdən 13 kiloqram narkotik aşkarlanıb."
    ]
  }
]
```

Поля:

* `event_type: string` — код типа события (англ., свободный словарь).
* `description: string` — краткое описание события (на азербайджанском).
* `date: string | null` — `YYYY-MM-DD`, если дата явно отдаётся статьёй.
* `location: string | null` — место события.
* `participants_persons: string[]` — имена персон (как в `entities.persons.name`).
* `participants_organizations: string[]`.
* `related_risk_types: string[]` — коды рисков.
* `evidence_sentences: string[]`.

### 1.2.5. `risks`

```json
"risks": [
  {
    "risk_type": "legal_proceedings",
    "description": "E. Əliyev barəsində həbs qətimkan tədbiri seçilməsi.",
    "persons_involved": ["Elvin Əliyev"],
    "organizations_involved": ["Daxili İşlər Nazirliyi"],
    "events_related": ["arrest"],
    "evidence_sentences": [
      "E.Əliyev barəsində məhkəmənin qərarı ilə həbs qətimkan tədbiri seçilib."
    ]
  }
]
```

* `risk_type: string` — **жёсткий словарь**:

  * `"corruption_bribery"`
  * `"money_laundering"`
  * `"fraud"`
  * `"sanctions_fines"`
  * `"legal_proceedings"`
  * `"bankruptcy"`
  * `"criminal_ties"`
  * `"conflict_of_interest"`

* `description: string` — краткое описание риска.

* `persons_involved: string[]`.

* `organizations_involved: string[]`.

* `events_related: string[]`.

* `evidence_sentences: string[]`.

---

# 2. Структура директорий

Структура каталогов следует из кода скриптов:

```text
dataset/
  articles/                 # сырые статьи: article_{id}.json или article_{id}.txt
  chatgpt/                  # промежуточная разметка от gpt-5.1
    paper_{id}.json
  gemini/                   # промежуточная разметка от gemini-3-pro-preview
    paper_{id}.json
  final/                    # финальные аннотации после LLM-судьи
    paper_{id}.json         # финальная разметка по article_id
    all_annotations_by_url.json  # финальный датасет {url -> annotation}
  metrics/                  # служебные файлы со статистикой и метриками
    annotation_stats.json
    merge_stats.json
    combined_annotations_stats.json
    metrics_entities_YYYYMMDD_HHMMSS.json
  logs/
    annotate.log
    merge_annotations.log
    combined_annotations.log
  selected_article_ids.txt  # список article_id, отобранных для датасета
```

---

# 3. Порядок запуска пайплайна

## Шаг 0. Подготовка окружения

1. В `.env` лежат:

   * `API_KEY` — ключ для LLM-провайдера,
   * `BASE_URL` (по умолчанию `https://api.aitunnel.ru/v1/`),
   * при использовании БД: `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`.
2. В `dataset/selected_article_ids.txt` — список целевых `article_id` (по одному на строку).
3. Сырые статьи лежат в Postgres.

## Шаг 1. Аннотация статей двумя LLM

```bash
python scripts/annotate_articles.py \
  --ids-path dataset/selected_article_ids.txt \
  --dataset-dir dataset \
  --log-level INFO
```

Опции: 

* `--dry-run` — обработать **только первую** статью (для теста).
* `--limit N` — аннотировать не более `N` статей.
* `--skip-db` — не подключаться к Postgres, использовать только файлы в `dataset/articles`.

Результат:

* `dataset/chatgpt/paper_{id}.json`
* `dataset/gemini/paper_{id}.json`
* `dataset/metrics/annotation_stats.json`
* прогрессбар по статьям (`tqdm`) + лог в `dataset/logs/annotate.log`.

## Шаг 2. Сведение разметки через LLM-судью

```bash
python scripts/merge_annotations.py \
  --ids-path dataset/selected_article_ids.txt \
  --dataset-dir dataset \
  --judge-model claude-3.5-sonnet \
  --log-level INFO
```

Опции: 

* `--dry-run` — только первая статья.
* `--limit N` — максимум `N` статей.
* `--skip-db` — не ходить в БД.
* `--judge-model` — модель-судья (по умолчанию берётся из `JUDGE_MODEL` или `"gemini-3-pro-preview"`).

Результат:

* `dataset/final/paper_{id}.json` — **финальная аннотация по статье**;
* `dataset/metrics/merge_stats.json`;

## Шаг 3. Агрегация финальной разметки по URL

```bash
python scripts/build_combined_annotations.py \
  --dataset-dir dataset \
  --ids-path dataset/selected_article_ids.txt \
  --log-level INFO
```

Опции: 

* `--use-glob` — вместо файла ID пройтись по всем `paper_*.json` в `dataset/final`.
* `--output` — путь к выходному JSON (по умолчанию `dataset/final/all_annotations_by_url.json`).
* `--stats-path` — путь к JSON со статистикой (по умолчанию `dataset/metrics/combined_annotations_stats.json`).

Результат:

* `dataset/final/all_annotations_by_url.json` — итоговый датасет `{url -> annotation}`;
* `dataset/metrics/combined_annotations_stats.json`;
* прогрессбар + лог `dataset/logs/combined_annotations.log`.

## Шаг 4. Замер метрик извлечения сущностей

```bash
python scripts/measure_entity_metrics.py \
  --pred path/to/model_annotations.json \
  --gold dataset/final/all_annotations_by_url.json \
  --level all \
  --log-level INFO
```

Опции: 

* `--pred` — JSON `{url -> annotation}` тестируемой модели (обязателен).
* `--gold` — эталон (по умолчанию `dataset/final/all_annotations_by_url.json`).
* `--output-dir` — каталог для файла метрик (по умолчанию `dataset/metrics`).
* `--level`:

  * `basic` — только основные поля,
  * `extended` — только расширенные,
  * `all` — и те, и другие.

Результат:

* `dataset/metrics/metrics_entities_YYYYMMDD_HHMMSS.json` — JSON с метриками.

Метрики считаются **только по пересечению URL** между `gold` и `pred` и по **точному совпадению строк** в соответствующих полях (после `strip`). Evidence-поля **не участвуют** в расчёте. 

---

# 4. Подробное описание скриптов

## 4.1. `annotate_articles.py`

Назначение: аннотировать азербайджанские новости двумя моделями (`gpt-5.1` и `gemini-3-pro-preview`) и сохранить промежуточные аннотации. 

### Вход

* `dataset/selected_article_ids.txt` — список ID.
* Сырые статьи:

  * либо `dataset/articles/article_{id}.json` / `article_{id}.txt`,
  * либо таблица `articles` в Postgres (`id, source_name, category_code, url, title, text`).

### Логика загрузки статьи

Класс `ArticleLoader`:

1. Пытается прочитать JSON `dataset/articles/article_{id}.json`:

   * поля: `text` или `article_text` или `body`.
   * метаданные: `source`, `category`, `url`, `title`.
2. Если JSON не найден, смотрит `article_{id}.txt`:

   * берёт только текст.
3. Если и файлов нет, а соединение с БД разрешено — читает из Postgres.
4. Если ничего не найдено — `ArticleNotFoundError`.

### LLM-вызовы и JSON-ремонт

* Для каждой статьи строится user-промпт (`build_user_prompt`) с:

  * article_id, source, category, url, title,
  * полным текстом статьи.
* System-промпт (`SYSTEM_PROMPT`) задаёт:

  * полную JSON-схему;
  * требования к языку/ключам/рискам;
  * требование **возвращать строго один JSON-объект без лишнего текста**.

Функция `call_model`:

1. Вызывает `client.chat.completions.create` с моделью:

   * `"gpt-5.1"` для ключа `chatgpt`,
   * `"gemini-3-pro-preview"` для ключа `gemini`.
2. Парсит ответ через `try_parse_json`:

   * сначала `json.loads` всего текста;
   * затем поиск `…` и попытка распарсить содержимое;
   * затем поиск первого сбалансированного блока `{ ... }`.
3. Если парсинг не удался:

   * запускает `repair_json_with_model` с отдельным `REPAIR_SYSTEM_PROMPT`, задача которого — **починить JSON**:

     * удалить лишний текст,
     * исправить синтаксис (запятые, кавычки),
     * вернуть один валидный объект.
4. Если и после ремонта JSON невалиден — попытка считается неуспешной; работает retry по API/форматным ошибкам (до `MAX_MODEL_RETRIES`).

### Выход и статистика

Для каждой модели (`chatgpt`, `gemini`):

* `dataset/chatgpt/paper_{id}.json` или `dataset/gemini/paper_{id}.json`.
* `annotation_exists` пропускает уже существующие файлы (не перезаписывает).
* Счётчики по модели в `stats`:

  * `total_ids`, `attempted`, `successful`, `skipped_existing`, `failed`,
  * `entity_counts` (persons, organizations, locations, events, risks).
* В конце `stats` сохраняется в `dataset/metrics/annotation_stats.json`.

Есть прогрессбар по статьям (`tqdm`) и лог в `dataset/logs/annotate.log`.

---

## 4.2. `merge_annotations.py`

Назначение: взять две разметки одной статьи (от `chatgpt` и `gemini`), прогнать через LLM-судью по секциям и получить финальную аннотацию в `dataset/final/paper_{id}.json`. 

### Вход

* `dataset/chatgpt/paper_{id}.json`
* `dataset/gemini/paper_{id}.json`
* текст и метаданные статьи (через `ArticleLoader`, как в `annotate_articles.py`).

Если есть только одна из аннотаций (chatgpt или gemini), скрипт всё равно работает, но отмечает это в статистике.

### Судья по секциям

Секции:

```python
SECTION_NAMES = ["persons", "organizations", "locations", "events", "risks"]
```

Вместо того, чтобы отдавать судье полный огромный JSON целиком, скрипт отдаёт **по одной секции за вызов**:

* `entities.persons`
* `entities.organizations`
* `entities.locations`
* `events`
* `risks`

System-промпт судьи (`JUDGE_SYSTEM_PROMPT`) жёстко требует: 

* использовать **текст статьи как единственный источник правды**;
* выбрасывать неподтверждённые сущности/события/риски;
* объединять дубликаты из A/B;
* нормализовать `risk_type` к фиксированному словарю;
* вернуть **один JSON-массив** без обёртки и комментариев.

User-промпт (`build_section_prompt`) содержит:

* `section_name`;
* метаданные статьи;
* полный текст статьи;
* `Section A (JSON array)` — массив из одной модели;
* `Section B (JSON array)` — массив из другой модели.

Функция `call_judge_for_section`:

1. Вызывает LLM с `JUDGE_SYSTEM_PROMPT`.
2. Пытается распарсить ответ как JSON-массив (`parse_json_array`):

   * сначала `json.loads`;
   * затем вырезание первого блока `[ ... ]`.
3. На ошибках — retries (до `MAX_RETRIES`).

### Fallback-мёрдж при ошибках судьи

Если судья так и не даёт валидный JSON-массив, используется fallback:

* для `persons`, `organizations`, `locations` — `merge_by_name`:

  * ключ — `name` (обрезанный),
  * для дубликатов берутся непустые поля из обеих версий;
* для `events` — `merge_events` c ключом `(event_type, description, date, location)`;
* для `risks` — `merge_risks` c ключом `(risk_type, description)`.

Счётчики `used_fallback` и `section_fallbacks[section_name]` фиксируют, где именно судья не справился.

### Формирование финальной аннотации

`final_annotation` собирается так: 

* верхний уровень:

  * `article_id` — из `Article`,
  * `language` — из `ann_a` или `ann_b`, иначе `"az"`,
  * `source`, `category`, `url`, `title` — приоритетно из `Article`, при отсутствии — из аннотаций.
* `entities`:

  * `persons`, `organizations`, `locations` — из `merged_sections`.
* `events` и `risks` — из `merged_sections`.

Файл сохраняется в:

```text
dataset/final/paper_{article_id}.json
```

Статистика (`merge_stats.json`) включает:

* `total_ids`, `attempted`, `successful`, `failed`,
* `skipped_existing`, `missing_input_annotations`,
* `used_fallback`, `section_fallbacks`,
* `entity_counts` по итоговым аннотациям.

---

## 4.3. `build_combined_annotations.py`

Назначение: собрать все финальные аннотации (`paper_{id}.json`) в один JSON `{url -> annotation}`. 

### Вход

* каталог `dataset/final` с файлами `paper_{id}.json`;
* список ID:

  * либо `dataset/selected_article_ids.txt`,
  * либо список ID, найденный по маске `paper_*.json` (`--use-glob`).

### Логика

1. Загружается список `article_ids`:

   * из `ids-path`, либо (если файл отсутствует/пустой) — через `discover_ids_from_glob`.
2. Для каждого `article_id`:

   * проверяется наличие `dataset/final/paper_{id}.json`;
   * файл читается в `annotation`;
   * извлекается `annotation["url"]`:

     * если нет или не строка — счётчик `missing_url`++;
     * если `url` уже встречался — `duplicate_url`++ и текущая запись пропускается;
     * иначе `combined[url] = annotation`.
3. В конце:

   * `combined` сохраняется в `dataset/final/all_annotations_by_url.json` (или путь из `--output`);
   * статистика сохраняется в `dataset/metrics/combined_annotations_stats.json` (или путь из `--stats-path`).

Поля статистики:

* `total_final_files` — сколько ID было в списке;
* `loaded_successfully`;
* `missing_url`, `duplicate_url`, `parse_error`, `missing_file`;
* `unique_urls`.

---

## 4.4. `measure_entity_metrics.py`

Назначение: посчитать метрики извлечения сущностей/событий/рисков путём сравнения двух файлов `{url -> annotation}`: `gold` и `pred`. 

### Вход

* `--gold` (по умолчанию `dataset/final/all_annotations_by_url.json`);
* `--pred` — тестируемый файл (обязателен);
* оба файла должны быть **JSON-объектами**, где:

  * ключ — URL (строка),
  * значение — аннотация по той же схеме, что в разделе 1.2.

### Поля для метрик

* **Basic** (`BASIC_FIELDS`):

  * `entities.persons.name`
  * `entities.organizations.name`
  * `entities.locations.name`
  * `events.event_type`

* **Extended** (`EXTENDED_FIELDS`):

  * `entities.persons.position`
  * `entities.persons.role_in_story`
  * `entities.persons.risk_types`
  * `entities.organizations.org_type`
  * `entities.organizations.country`
  * `entities.organizations.risk_types`
  * `entities.locations.country`
  * `events.description`
  * `events.date`
  * `events.location`
  * `events.participants_persons`
  * `events.participants_organizations`
  * `events.related_risk_types`
  * `risks.risk_type`
  * `risks.description`
  * `risks.persons_involved`
  * `risks.organizations_involved`
  * `risks.events_related`

**Важно:** поля `evidence_sentences` нигде не используются при расчёте метрик.

### Алгоритм

1. Загружаются `gold` и `pred` как `Dict[str, Any]`.

2. Вычисляется пересечение URL: `common_urls = gold.keys() & pred.keys()`.

3. Для каждого поля `field` из выбранного набора (`basic`, `extended` или `all`) и для каждой статьи:

   * `extract_values(article, field)` извлекает **множество строк**:

     * для имён — `name`,
     * для списков (`risk_types`, `participants_*`) — объединённое множество,
     * все строки проходят через `normalize_strings` (обрезка пробелов, отбрасывание пустых).
   * дальше считаются:

     * `tp = |gold_values ∩ pred_values|`
     * `fp = |pred_values \ gold_values|`
     * `fn = |gold_values \ pred_values|`
   * TP/FP/FN суммируются по всем URL (микро-агрегация).

4. Для каждого поля считаются:

   * precision, recall, F1 (с `None`, если нет знаменателя).

5. Результат сохраняется в:

```text
dataset/metrics/metrics_entities_YYYYMMDD_HHMMSS.json
```

Структура файла метрик:

```json
{
  "timestamp": "2025-12-11T10:30:00",
  "gold_path": "dataset/final/all_annotations_by_url.json",
  "pred_path": "path/to/model_annotations.json",
  "gold_url_count": 200,
  "pred_url_count": 200,
  "common_url_count": 195,
  "level": "all",
  "metrics": {
    "entities.persons.name": {
      "tp": 100,
      "fp": 20,
      "fn": 30,
      "precision": 0.8333,
      "recall": 0.7692,
      "f1": 0.8000
    },
    "...": { ... }
  }
}
```