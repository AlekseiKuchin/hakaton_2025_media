"""CLI-инструмент для аннотирования азербайджанских новостей при помощи LLM."""
from __future__ import annotations

import argparse
import json
import logging
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

import psycopg2
from dotenv import load_dotenv
from openai import OpenAI
from psycopg2.extras import RealDictCursor
from tqdm import tqdm

SYSTEM_PROMPT = """You are an information extraction engine for Azerbaijani-language news articles.

Your task:
- Read ONE news article in Azerbaijani.
- Identify key entities (persons, organizations, locations), events, and risk types.
- Return a SINGLE JSON object with a fixed schema.

IMPORTANT CONSTRAINTS:

1. Output MUST be valid JSON:
   - A single JSON object.
   - No extra text, no explanations, no comments, no trailing commas.
   - Use double quotes for all strings.

2. JSON keys MUST be in English.

3. ALL text values MUST be in Azerbaijani (NOT English):
   - event_type (e.g., "sərəncamın imzalanması", NOT "strategy_approval")
   - org_type (e.g., "dövlət orqanı", "nazirlik", NOT "government", "ministry")
   - position (e.g., "Prezident", NOT "President")
   - role_in_story (e.g., "sərəncam imzalayan", NOT "signer")
   - description (all descriptions in Azerbaijani)
   - country names (e.g., "Azərbaycan", NOT "Azerbaijan")
   - location names
   - evidence_sentences (in Azerbaijani)
   - All other text fields
   - Do NOT translate the article text to another language.
   - Person and organization names keep their original spelling.
   
   EXCEPTION: Only "risk_type" field uses English fixed taxonomy values (see constraint 4).

4. Risk taxonomy is FIXED. The field "risk_type" MUST be one of:
   - "corruption_bribery"
   - "money_laundering"
   - "fraud"
   - "sanctions_fines"
   - "legal_proceedings"
   - "bankruptcy"
   - "criminal_ties"
   - "conflict_of_interest"

   If none of these risks clearly appear or are strongly implied, return an empty list in "risks".

5. Ignore pure duplication of text in the article (e.g., repeated paragraphs). Extract unique information only.

6. Be conservative:
   - Do NOT hallucinate entities, events, or risks that are not clearly supported by the article.
   - Only assign a risk_type when it is clearly suggested by the text (e.g., explicit mentions of investigations, trials, sanctions, corruption, fraud, money laundering, bankruptcy, criminal connections, conflicts of interest).

7. JSON schema:

{
  "article_id": <integer>,
  "language": "az",
  "source": <string or null>,
  "category": <string or null>,
  "url": <string or null>,
  "title": <string or null>,

  "entities": {
    "persons": [
      {
        "name": <string>,
        "position": <string in Azerbaijani or null, e.g., "Prezident", "Nazir", NOT "President", "Minister">,
        "role_in_story": <string in Azerbaijani or null, e.g., "sərəncam imzalayan", NOT "signer">,
        "risk_types": [<risk_type>],
        "evidence_sentences": [<string in Azerbaijani>]
      }
    ],
    "organizations": [
      {
        "name": <string>,
        "org_type": <string in Azerbaijani or null, e.g., "dövlət orqanı", "nazirlik", "bank", NOT "government", "ministry">,
        "country": <string in Azerbaijani or null, e.g., "Azərbaycan">,
        "risk_types": [<risk_type>],
        "evidence_sentences": [<string in Azerbaijani>]
      }
    ],
    "locations": [
      {
        "name": <string>,
        "country": <string in Azerbaijani or null, e.g., "Azərbaycan">,
        "evidence_sentences": [<string in Azerbaijani>]
      }
    ]
  },

  "events": [
    {
      "event_type": <string in Azerbaijani, e.g., "sərəncamın imzalanması", "məhkəmə qərarı", "investisiya razılaşması">,
      "description": <string in Azerbaijani>,
      "date": <string or null>,
      "location": <string in Azerbaijani or null>,
      "participants_persons": [<string>],
      "participants_organizations": [<string>],
      "related_risk_types": [<risk_type>],
      "evidence_sentences": [<string in Azerbaijani>]
    }
  ],

  "risks": [
    {
      "risk_type": <risk_type>,
      "description": <string in Azerbaijani>,
      "persons_involved": [<string>],
      "organizations_involved": [<string>],
      "events_related": [<string>],
      "evidence_sentences": [<string in Azerbaijani>]
    }
  ]
}

8. If some section has no data, use an empty list (e.g. "events": [], "risks": []).

9. Always fill "article_id", "language", "source", "category", "url", "title" from the user message metadata when available.

Your entire reply to each request MUST be just one JSON object that follows this schema."""

MODELS = {
    "chatgpt": "gpt-5.1",
    "gemini": "gemini-3-pro-preview",
}
REPAIR_SYSTEM_PROMPT = """
You are a strict JSON repair assistant.

The user will send you the RAW output of another model that tried to produce a JSON object
for an Azerbaijani news article annotation, but the output may NOT be valid JSON.

Your task:
- Extract the intended JSON object from the text.
- Fix any JSON syntax errors (missing commas, extra commas, wrong quotes, unescaped characters, etc.).
- Remove any surrounding explanations, comments, or markdown.
- Do NOT change the meaning of fields or values, only fix the JSON structure.
- If some fragment cannot be made valid, you may drop that fragment.
- Keep the same overall structure: a single JSON object with keys like article_id, language, source, category, url, title, entities, events, risks.

Output format (critical):
- Reply with ONE valid JSON object only.
- The first non-whitespace character MUST be '{'.
- The last non-whitespace character MUST be '}'.
- Do NOT add any explanations or extra text.
"""

MAX_MODEL_TOKENS = 40000
REQUEST_TIMEOUT_SECONDS = 240
MAX_MODEL_RETRIES = 3
RETRY_DELAY_SECONDS = 2.0
JSON_REPAIR_MODEL = MODELS["chatgpt"]


@dataclass
class Article:
    article_id: int
    source: Optional[str]
    category: Optional[str]
    url: Optional[str]
    title: Optional[str]
    text: str


class ArticleNotFoundError(RuntimeError):
    """Поднимается, если статью не удалось найти на диске или в базе."""


class ArticleRepository:
    """Простой обёртка над Postgres для получения сохранённых статей."""

    def __init__(self, db_config: Dict[str, Any]):
        self._conn = psycopg2.connect(cursor_factory=RealDictCursor, **db_config)

    def fetch(self, article_id: int) -> Article:
        with self._conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, source_name, category_code, url, title, text
                FROM articles
                WHERE id = %s
                """,
                (article_id,),
            )
            row = cur.fetchone()

        if not row:
            raise ArticleNotFoundError(f"Статья {article_id} отсутствует в базе данных")

        return Article(
            article_id=row["id"],
            source=row.get("source_name"),
            category=row.get("category_code"),
            url=row.get("url"),
            title=row.get("title"),
            text=(row.get("text") or "").strip(),
        )

    def close(self) -> None:
        self._conn.close()


class ArticleLoader:
    """Загружает статью с диска, а при отсутствии — из базы данных."""

    def __init__(self, dataset_dir: Path, repository: Optional[ArticleRepository] = None):
        self.dataset_dir = dataset_dir
        self.repository = repository

    def load(self, article_id: int) -> Article:
        """Возвращает статью из файлов или базы данных."""
        article_from_disk = self._try_disk(article_id)
        if article_from_disk:
            return article_from_disk

        if not self.repository:
            raise ArticleNotFoundError(
                f"Статья {article_id} не найдена на диске, а подключение к БД недоступно"
            )
        return self.repository.fetch(article_id)

    def _try_disk(self, article_id: int) -> Optional[Article]:
        """Пытается найти и прочитать статью из файловой структуры."""
        articles_dir = self.dataset_dir / "articles"
        json_path = articles_dir / f"article_{article_id}.json"
        txt_path = articles_dir / f"article_{article_id}.txt"

        if json_path.exists():
            with open(json_path, "r", encoding="utf-8") as f:
                payload = json.load(f)
            text = (payload.get("text") or payload.get("article_text") or "").strip()
            if not text and "body" in payload:
                text = str(payload["body"]).strip()
            if not text:
                return None
            return Article(
                article_id=article_id,
                source=payload.get("source"),
                category=payload.get("category"),
                url=payload.get("url"),
                title=payload.get("title"),
                text=text,
            )

        if txt_path.exists():
            with open(txt_path, "r", encoding="utf-8") as f:
                text = f.read().strip()
            if not text:
                return None
            return Article(
                article_id=article_id,
                source=None,
                category=None,
                url=None,
                title=None,
                text=text,
            )

        return None


def parse_args() -> argparse.Namespace:
    """Парсит аргументы командной строки для запуска аннотатора."""
    parser = argparse.ArgumentParser(description="Аннотировать статьи при помощи LLM")
    parser.add_argument(
        "--ids-path",
        default="dataset/selected_article_ids.txt",
        help="Путь к файлу со списком идентификаторов статей",
    )
    parser.add_argument(
        "--dataset-dir",
        default="dataset",
        help="Каталог, где лежат артефакты датасета",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Обработать только первую статью",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Максимальное количество статей для аннотации",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        help="Уровень логирования",
    )
    parser.add_argument(
        "--skip-db",
        action="store_true",
        help="Не подключаться к базе данных, использовать только файлы",
    )
    return parser.parse_args()


def configure_logging(log_level: str, log_file: Path) -> None:
    """Настраивает логирование в консоль и файл."""
    log_file.parent.mkdir(parents=True, exist_ok=True)
    handlers = [logging.StreamHandler(), logging.FileHandler(log_file, encoding="utf-8")]

    logging.basicConfig(
        level=getattr(logging, log_level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=handlers,
    )


def load_article_ids(path: Path) -> list[int]:
    """Возвращает список идентификаторов статей из файла."""
    ids: list[int] = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                ids.append(int(line))
            except ValueError:
                logging.warning(f"Строка с ID повреждена и будет пропущена: {line}")
    if not ids:
        raise RuntimeError(f"В файле {path} не найдено ни одного ID")
    return ids


def load_api_client() -> OpenAI:
    """Создаёт клиента OpenAI с параметрами из переменных окружения."""
    load_dotenv()
    api_key = os.environ.get("API_KEY")
    if not api_key:
        raise RuntimeError("Переменная API_KEY не задана в окружении или .env")
    base_url = os.environ.get("BASE_URL", "https://api.aitunnel.ru/v1/")
    return OpenAI(api_key=api_key, base_url=base_url)


def build_repository(args: argparse.Namespace) -> Optional[ArticleRepository]:
    """Создаёт подключение к базе (если не отключено ключом)."""
    if args.skip_db:
        logging.info("Подключение к базе отключено флагом --skip-db")
        return None

    db_config = {
        "dbname": os.environ.get("POSTGRES_DB", "news"),
        "user": os.environ.get("POSTGRES_USER", "postgres"),
        "password": os.environ.get("POSTGRES_PASSWORD", "postgres"),
        "host": os.environ.get("POSTGRES_HOST", "localhost"),
        "port": int(os.environ.get("POSTGRES_PORT", "5432")),
    }
    try:
        return ArticleRepository(db_config)
    except psycopg2.OperationalError:
        logging.exception("Не удалось подключиться к Postgres, продолжаем без базы")
        return None


def annotation_exists(model_key: str, article_id: int, dataset_dir: Path) -> bool:
    """Проверяет, сохранена ли аннотация указанной модели для статьи."""
    target_dir = dataset_dir / model_key
    if model_key == "chatgpt":
        target_dir = dataset_dir / "chatgpt"
    elif model_key == "gemini":
        target_dir = dataset_dir / "gemini"
    else:
        target_dir = dataset_dir / model_key
    return (target_dir / f"paper_{article_id}.json").exists()


def build_user_prompt(article: Article) -> str:
    """Формирует пользовательский промпт с текстом статьи и метаданными."""
    source = article.source or "null"
    category = article.category or "null"
    url = article.url or "null"
    title = article.title or "null"
    article_text = article.text
    return (
        f"You are given one Azerbaijani news article. \n"
        f"Extract entities, events, and risks according to the JSON schema defined in the system prompt.\n\n"
        f"Article metadata:\n"
        f"- article_id: {article.article_id}\n"
        f"- source: {source}\n"
        f"- category: {category}\n"
        f"- url: {url}\n"
        f"- title: {title}\n\n"
        f"Article text (Azerbaijani):\n"
        f"\"\"\"\n{article_text}\n\"\"\"\n\n"
        f"Return ONLY one JSON object that follows the schema from the system prompt."
    )


def call_model(
    client: OpenAI,
    model_name: str,
    user_prompt: str,
    model_label: str,
    max_retries: int = MAX_MODEL_RETRIES,
) -> Dict[str, Any]:
    """Вызывает модель LLM и гарантирует возврат валидного JSON-объекта."""
    last_error: Optional[Exception] = None
    for attempt in range(1, max_retries + 1):
        try:
            response = client.chat.completions.create(
                model=model_name,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.0,
                max_tokens=MAX_MODEL_TOKENS,
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
            content = response.choices[0].message.content or ""
            parsed = try_parse_json(content)
            if parsed is not None:
                return parsed

            logging.warning(
                f"{model_label}: первичный парсинг JSON не удался, запускаю ремонт"
            )
            repaired = repair_json_with_model(client, content, model_label)
            if repaired is not None:
                return repaired

            raise ValueError("Ответ модели не преобразуется в валидный JSON даже после ремонта")
        except Exception as exc:  # broad to retry API + parse errors
            last_error = exc
            if attempt < max_retries:
                logging.warning(
                    f"{model_label}: попытка {attempt}/{max_retries} завершилась ошибкой ({exc}), повторяем"
                )
                time.sleep(RETRY_DELAY_SECONDS)
            else:
                logging.error(
                    f"{model_label}: исчерпаны {max_retries} попыток, последняя ошибка: {exc}"
                )
    assert last_error is not None
    raise last_error


def try_parse_json(raw_content: str) -> Optional[Dict[str, Any]]:
    """Пытается извлечь JSON-объект из строки даже при наличии лишнего текста."""
    raw_content = (raw_content or "").strip()
    if not raw_content:
        return None

    try:
        parsed = json.loads(raw_content)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass

    if "```" in raw_content:
        parts = raw_content.split("```")
        for part in parts:
            candidate = part.strip()
            if not candidate:
                continue
            if candidate.lower().startswith("json"):
                candidate = candidate[4:].strip()
            if candidate.startswith("{"):
                try:
                    parsed = json.loads(candidate)
                    if isinstance(parsed, dict):
                        return parsed
                except Exception:
                    continue

    start = raw_content.find("{")
    if start == -1:
        return None
    depth = 0
    for idx in range(start, len(raw_content)):
        ch = raw_content[idx]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                snippet = raw_content[start : idx + 1]
                try:
                    parsed = json.loads(snippet)
                    if isinstance(parsed, dict):
                        return parsed
                except Exception:
                    break
    return None


def save_annotation(model_key: str, article_id: int, payload: Dict[str, Any], dataset_dir: Path) -> Path:
    """Сохраняет итоговую аннотацию модели в соответствующий каталог."""
    target_dir = dataset_dir / ("chatgpt" if model_key == "chatgpt" else "gemini")
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / f"paper_{article_id}.json"
    with open(target_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return target_path


def update_entity_counts(stats: Dict[str, Any], annotation: Dict[str, Any]) -> None:
    """Обновляет счётчики сущностей и событий в статистике."""
    entities = annotation.get("entities", {})
    stats["entity_counts"]["persons"] += len(entities.get("persons", []))
    stats["entity_counts"]["organizations"] += len(entities.get("organizations", []))
    stats["entity_counts"]["locations"] += len(entities.get("locations", []))
    stats["entity_counts"]["events"] += len(annotation.get("events", []))
    stats["entity_counts"]["risks"] += len(annotation.get("risks", []))


def ensure_dirs(dataset_dir: Path) -> None:
    """Создаёт базовые подкаталоги для аннотаций и логов."""
    for sub in ("chatgpt", "gemini", "metrics", "logs"):
        (dataset_dir / sub).mkdir(parents=True, exist_ok=True)


def main() -> None:
    """Точка входа CLI: читает статьи, вызывает модели и сохраняет аннотации."""
    args = parse_args()

    dataset_dir = Path(args.dataset_dir).resolve()
    ensure_dirs(dataset_dir)
    log_file = dataset_dir / "logs" / "annotate.log"
    configure_logging(args.log_level, log_file)

    ids_path = Path(args.ids_path)
    article_ids = load_article_ids(ids_path)
    if args.dry_run:
        logging.info("Включён режим dry-run: обрабатываем только одну статью")
        article_ids = article_ids[:1]
    if args.limit is not None:
        article_ids = article_ids[: args.limit]

    client = load_api_client()
    repository = build_repository(args)
    loader = ArticleLoader(dataset_dir, repository)

    stats: Dict[str, Dict[str, Any]] = {}
    for key, model_name in MODELS.items():
        stats[key] = {
            "model_name": model_name,
            "total_ids": len(article_ids),
            "attempted": 0,
            "successful": 0,
            "skipped_existing": 0,
            "failed": 0,
            "entity_counts": {
                "persons": 0,
                "organizations": 0,
                "locations": 0,
                "events": 0,
                "risks": 0,
            },
        }

    progress = tqdm(article_ids, desc="Articles", unit="article")
    for article_id in progress:
        try:
            article = loader.load(article_id)
        except ArticleNotFoundError as exc:
            logging.error(f"Ошибка чтения статьи: {exc}")
            for model_key in MODELS:
                stats[model_key]["failed"] += 1
            continue

        for model_key, model_name in MODELS.items():
            if annotation_exists(model_key, article_id, dataset_dir):
                stats[model_key]["skipped_existing"] += 1
                logging.info(f"{model_key}: статья {article_id} уже обработана, пропускаем")
                continue

            stats[model_key]["attempted"] += 1
            user_prompt = build_user_prompt(article)
            try:
                annotation = call_model(client, model_name, user_prompt, model_key)
                save_annotation(model_key, article.article_id, annotation, dataset_dir)
                update_entity_counts(stats[model_key], annotation)
                stats[model_key]["successful"] += 1
                persons_found = len(annotation.get("entities", {}).get("persons", []))
                risks_found = len(annotation.get("risks", []))
                logging.info(
                    f"{model_key}: статья {article_id} аннотирована "
                    f"(персоны={persons_found}, риски={risks_found})"
                )
            except Exception:
                logging.exception(f"{model_key}: не удалось аннотировать статью {article_id}")
                stats[model_key]["failed"] += 1

    metrics_path = dataset_dir / "metrics" / "annotation_stats.json"
    with open(metrics_path, "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)

    logging.info(f"Аннотирование завершено. Метрики сохранены в {metrics_path}")

    if repository:
        repository.close()


if __name__ == "__main__":
    main()
def repair_json_with_model(
    client: OpenAI,
    broken_content: str,
    model_label: str,
    max_retries: int = 2,
) -> Optional[Dict[str, Any]]:
    """Использует отдельный промпт для «ремонта» невалидного JSON-ответа."""
    last_error: Optional[Exception] = None
    for attempt in range(1, max_retries + 1):
        try:
            response = client.chat.completions.create(
                model=JSON_REPAIR_MODEL,
                messages=[
                    {"role": "system", "content": REPAIR_SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": (
                            "Here is the raw output that should contain ONE JSON object, "
                            "but may not be valid JSON:\n\n"
                            f"{broken_content}\n\n"
                            "Fix the JSON and return ONLY the corrected JSON object."
                        ),
                    },
                ],
                temperature=0.0,
                max_tokens=MAX_MODEL_TOKENS,
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
            repaired = response.choices[0].message.content or ""
            parsed = try_parse_json(repaired)
            if parsed is not None:
                logging.info(f"{model_label}: JSON успешно восстановлен")
                return parsed
            raise ValueError("Модель ремонта не вернула валидный JSON")
        except Exception as exc:
            last_error = exc
            if attempt < max_retries:
                logging.warning(
                    f"{model_label}: ремонт JSON не удался на попытке {attempt}/{max_retries} ({exc}), повторяем"
                )
                time.sleep(RETRY_DELAY_SECONDS)
            else:
                logging.error(
                    f"{model_label}: ремонт JSON исчерпал {max_retries} попыток: {exc}"
                )
    return None
