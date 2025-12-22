"""Запуск модели через API для получения аннотаций по статьям."""
from __future__ import annotations

import argparse
import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

import psycopg2
from psycopg2.extras import RealDictCursor
from openai import OpenAI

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


@dataclass
class ArticleRecord:
    """Статья, подготовленная для инференса модели."""

    article_id: int
    source: Optional[str]
    category: Optional[str]
    url: Optional[str]
    title: Optional[str]
    text: str


def setup_logging(level: str) -> None:
    """Настраивает логирование."""
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)s | %(message)s",
    )


def parse_args() -> argparse.Namespace:
    """Возвращает аргументы командной строки."""
    parser = argparse.ArgumentParser(description="Аннотирование статей моделью через API")
    parser.add_argument(
        "--ids-path",
        type=Path,
        default=Path("dataset/selected_article_ids.txt"),
        help="Список article_id (по умолчанию dataset/selected_article_ids.txt)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("dataset/llama3"),
        help="Куда сохранять paper_{id}.json с выводом модели",
    )
    parser.add_argument(
        "--api-base-url",
        default=os.environ.get("API_BASE_URL", "http://localhost:1337"),
        help="Базовый URL API (по умолчанию из переменной окружения API_BASE_URL или http://localhost:1337)",
    )
    parser.add_argument(
        "--api-key",
        default=os.environ.get("API_KEY", "123123123"),
        help="API ключ (по умолчанию из переменной окружения API_KEY или 123123123)",
    )
    parser.add_argument(
        "--model",
        default=os.environ.get("API_MODEL", "Jan-v1-4B-Q4_K_M"),
        help="Название модели (по умолчанию из переменной окружения API_MODEL или Jan-v1-4B-Q4_K_M)",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=20000,
        help="Максимальное число генерируемых токенов (по умолчанию 20000)",
    )
    parser.add_argument(
        "--temperature",
        type=float,
        default=0.0,
        help="Температура выборки",
    )
    parser.add_argument(
        "--top-p",
        type=float,
        default=0.9,
        help="Top-p для сэмплинга",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Ограничение на число статей",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Перезаписывать существующие paper_{id}.json",
    )
    parser.add_argument(
        "--build-combined",
        action="store_true",
        help="Создать all_annotations_by_url.json после обработки (для совместимости с measure_entity_metrics.py)",
    )
    parser.add_argument(
        "--combined-output",
        type=Path,
        default=None,
        help="Путь к файлу all_annotations_by_url.json (по умолчанию <output-dir>/all_annotations_by_url.json)",
    )
    parser.add_argument(
        "--api-timeout",
        type=float,
        default=2000.0,
        help="Таймаут для API запросов в секундах (по умолчанию 600)",
    )
    parser.add_argument(
        "--max-text-chars",
        type=int,
        default=35000,
        help="Максимальная длина текста статьи в символах (по умолчанию 15000, для контекста модели 8192 токенов)",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        help="Уровень логирования",
    )
    return parser.parse_args()


def create_api_client(base_url: str, api_key: str, timeout: float = 300.0) -> OpenAI:
    """Создаёт клиент OpenAI-совместимого API."""
    return OpenAI(
        base_url=base_url,
        api_key=api_key,
        timeout=timeout,
    )


def load_ids(ids_path: Path, limit: Optional[int]) -> List[int]:
    """Возвращает список идентификаторов, опционально обрезанный по limit."""
    ids: List[int] = []
    with ids_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                ids.append(int(line))
            except ValueError:
                logging.warning("Пропущен некорректный article_id: %s", line)
    if limit is not None:
        ids = ids[:limit]
    return ids


def load_db_config() -> dict:
    """Возвращает параметры подключения к Postgres."""
    return {
        "dbname": os.environ.get("POSTGRES_DB", "news"),
        "user": os.environ.get("POSTGRES_USER", "postgres"),
        "password": os.environ.get("POSTGRES_PASSWORD", "postgres"),
        "host": os.environ.get("POSTGRES_HOST", "localhost"),
        "port": int(os.environ.get("POSTGRES_PORT", "5432")),
        "cursor_factory": RealDictCursor,
    }


class ArticleRepository:
    """Чтение статей из таблицы articles."""

    def __init__(self, config: dict):
        self._conn = psycopg2.connect(**config)

    def fetch(self, article_id: int) -> Optional[ArticleRecord]:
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
            logging.warning("article_id=%s не найден в таблице articles", article_id)
            return None

        text = (row.get("text") or "").strip()
        if not text:
            logging.warning("article_id=%s: пустой текст в базе", article_id)
            return None

        return ArticleRecord(
            article_id=row["id"],
            source=row.get("source_name"),
            category=row.get("category_code"),
            url=row.get("url"),
            title=row.get("title"),
            text=text,
        )

    def close(self) -> None:
        self._conn.close()


def truncate_text(text: str, max_chars: int = 15000) -> str:
    """
    Обрезает текст статьи до максимальной длины.
    Оставляет первые max_chars символов, стараясь не обрезать по середине слова.
    """
    if len(text) <= max_chars:
        return text
    
    truncated = text[:max_chars]
    # Пытаемся обрезать на границе предложения или слова
    last_period = truncated.rfind('.')
    last_space = truncated.rfind(' ')
    
    if last_period > max_chars * 0.8:  # Если точка не слишком близко к началу
        return truncated[:last_period + 1]
    elif last_space > max_chars * 0.8:
        return truncated[:last_space]
    
    return truncated + "..."


def build_user_prompt(article: ArticleRecord, max_text_chars: int = 15000) -> str:
    """
    Формирует текст пользовательского промпта.
    Обрезает текст статьи, если он слишком длинный для контекста модели.
    """
    source = article.source or "null"
    category = article.category or "null"
    url = article.url or "null"
    title = article.title or "null"
    
    # Обрезаем текст статьи, чтобы промпт поместился в контекст модели
    article_text = truncate_text(article.text, max_text_chars)
    was_truncated = len(article.text) > len(article_text)
    
    if was_truncated:
        logging.warning(
            "Текст статьи %s обрезан с %d до %d символов для соответствия контексту модели",
            article.article_id,
            len(article.text),
            len(article_text),
        )
    
    return (
        "You are given one Azerbaijani news article.\n"
        "Extract entities, events, and risks according to the JSON schema defined in the system prompt.\n\n"
        f"Article metadata:\n"
        f"- article_id: {article.article_id}\n"
        f"- source: {source}\n"
        f"- category: {category}\n"
        f"- url: {url}\n"
        f"- title: {title}\n\n"
        "Article text (Azerbaijani):\n"
        f"\"\"\"\n{article_text}\n\"\"\"\n\n"
        "Return ONLY one JSON object that follows the schema from the system prompt."
    )




def generate_completion(
    client: OpenAI,
    model: str,
    system_prompt: str,
    user_prompt: str,
    max_tokens: int,
    temperature: float,
    top_p: float,
    enable_thinking: bool = False,
) -> str:
    """Генерирует продолжение текста через API."""
    # Параметры запроса
    request_params = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "max_tokens": max_tokens,
        "temperature": temperature,
        "top_p": top_p,
    }
    
    # Отключаем режим размышления через extra_body (для Jan API и других совместимых)
    if not enable_thinking:
        request_params["extra_body"] = {"enable_thinking": False}
    
    response = client.chat.completions.create(**request_params)
    content = response.choices[0].message.content
    if content is None:
        return ""
    return content.strip()


def extract_json_object(text: str) -> Optional[Dict[str, object]]:
    """Пытается выделить JSON-объект из произвольного текста."""
    candidates: List[str] = []
    stripped = text.strip()
    if stripped:
        candidates.append(stripped)

    if "```" in text:
        for chunk in text.split("```"):
            chunk = chunk.strip()
            if chunk:
                candidates.append(chunk)

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidates.append(text[start : end + 1])

    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            continue
    return None


def save_annotation(path: Path, annotation: Dict[str, object]) -> None:
    """Сохраняет аннотацию модели."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(annotation, f, ensure_ascii=False, indent=2)


def build_combined_file(
    article_ids: List[int],
    output_dir: Path,
    combined_output: Path,
) -> None:
    """Собирает все paper_{id}.json в один файл all_annotations_by_url.json."""
    combined: Dict[str, Dict[str, object]] = {}
    stats = {
        "total_files": len(article_ids),
        "loaded": 0,
        "missing_url": 0,
        "duplicate_url": 0,
        "missing_file": 0,
        "parse_error": 0,
    }
    
    for article_id in article_ids:
        paper_path = output_dir / f"paper_{article_id}.json"
        if not paper_path.exists():
            logging.debug("Файл paper_%s.json не найден, пропускаю", article_id)
            stats["missing_file"] += 1
            continue
        
        try:
            with paper_path.open("r", encoding="utf-8") as f:
                annotation = json.load(f)
        except Exception as exc:
            logging.warning("Ошибка при чтении paper_%s.json: %s", article_id, exc)
            stats["parse_error"] += 1
            continue
        
        stats["loaded"] += 1
        
        url = annotation.get("url")
        if not url or not isinstance(url, str):
            logging.warning("paper_%s.json: отсутствует или некорректный URL", article_id)
            stats["missing_url"] += 1
            continue
        
        if url in combined:
            logging.warning(
                "paper_%s.json: дублирующийся URL (%s), сохраняем первую версию",
                article_id,
                url,
            )
            stats["duplicate_url"] += 1
            continue
        
        combined[url] = annotation
    
    combined_output.parent.mkdir(parents=True, exist_ok=True)
    with combined_output.open("w", encoding="utf-8") as f:
        json.dump(combined, f, ensure_ascii=False, indent=2)
    
    logging.info(
        "Создан файл %s: %d уникальных URL (загружено: %d, пропущено: %d)",
        combined_output,
        len(combined),
        stats["loaded"],
        stats["missing_file"] + stats["parse_error"] + stats["missing_url"],
    )




def main() -> None:
    args = parse_args()
    setup_logging(args.log_level)

    client = create_api_client(args.api_base_url, args.api_key, timeout=args.api_timeout)
    article_ids = load_ids(args.ids_path, args.limit)
    logging.info("Будет обработано статей: %s", len(article_ids))
    logging.info("Используется API: %s, модель: %s", args.api_base_url, args.model)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    db_config = load_db_config()

    try:
        repository = ArticleRepository(db_config)
    except psycopg2.OperationalError as exc:
        logging.error("Не удалось подключиться к базе данных: %s", exc)
        raise SystemExit(1)

    try:
        for article_id in article_ids:
            output_path = args.output_dir / f"paper_{article_id}.json"
            raw_path = output_path.with_suffix(".raw.txt")
            
            # Пропускаем только если есть успешный JSON файл и не указан --overwrite
            if output_path.exists() and not args.overwrite:
                logging.info("Статья %s уже обработана (paper_%s.json существует), пропускаю", article_id, article_id)
                continue
            
            # Если есть только .raw.txt (неудачная попытка), переобрабатываем
            if raw_path.exists() and not output_path.exists():
                logging.info("Статья %s имеет только .raw.txt (предыдущая попытка неудачна), переобрабатываю", article_id)

            article = repository.fetch(article_id)
            if not article:
                continue

            user_prompt = build_user_prompt(article, max_text_chars=args.max_text_chars)
            logging.info("Генерация для article_id=%s", article_id)
            
            try:
                raw_output = generate_completion(
                    client=client,
                    model=args.model,
                    system_prompt=SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                    max_tokens=args.max_tokens,
                    temperature=args.temperature,
                    top_p=args.top_p,
                    enable_thinking=False,  # Отключаем режим размышления
                )
            except Exception as exc:
                error_str = str(exc)
                # Проверяем, является ли это ошибкой превышения контекста
                if "exceed_context_size" in error_str or "exceeds the available context" in error_str:
                    logging.error(
                        "Статья %s превышает контекст модели даже после обрезки. "
                        "Попробуйте уменьшить --max-text-chars или пропустите эту статью. Ошибка: %s",
                        article_id,
                        error_str[:200],
                    )
                    # Сохраняем информацию об ошибке
                    error_path = args.output_dir / f"paper_{article_id}.context_error.txt"
                    with error_path.open("w", encoding="utf-8") as f:
                        f.write(f"Context size error for article_id={article_id}\n")
                        f.write(f"Original text length: {len(article.text)} chars\n")
                        f.write(f"Truncated text length: {len(truncate_text(article.text, args.max_text_chars))} chars\n")
                        f.write(f"Error: {error_str}\n")
                else:
                    logging.error(
                        "Ошибка при генерации для article_id=%s: %s",
                        article_id,
                        exc,
                    )
                continue

            if not raw_output:
                logging.error(
                    "Пустой ответ от API для article_id=%s",
                    article_id,
                )
                continue
            
            annotation = extract_json_object(raw_output)
            if not annotation:
                logging.error(
                    "Не удалось извлечь JSON для article_id=%s, сырой ответ сохранён рядом",
                    article_id,
                )
                raw_path = output_path.with_suffix(".raw.txt")
                with raw_path.open("w", encoding="utf-8") as f:
                    f.write(raw_output if raw_output else "(пустой ответ)")
                logging.debug("Сырой ответ сохранён в %s", raw_path)
                continue

            # Заполняем обязательные поля для совместимости с measure_entity_metrics.py
            annotation.setdefault("article_id", article.article_id)
            annotation.setdefault("language", "az")
            annotation.setdefault("source", article.source)
            annotation.setdefault("category", article.category)
            annotation.setdefault("url", article.url)
            annotation.setdefault("title", article.title)
            
            # Инициализируем структуру entities, events, risks если их нет
            if "entities" not in annotation:
                annotation["entities"] = {}
            if "persons" not in annotation["entities"]:
                annotation["entities"]["persons"] = []
            if "organizations" not in annotation["entities"]:
                annotation["entities"]["organizations"] = []
            if "locations" not in annotation["entities"]:
                annotation["entities"]["locations"] = []
            if "events" not in annotation:
                annotation["events"] = []
            if "risks" not in annotation:
                annotation["risks"] = []

            save_annotation(output_path, annotation)
        
        if args.build_combined:
            logging.info("Создание файла all_annotations_by_url.json...")
            combined_output = args.combined_output or (args.output_dir / "all_annotations_by_url.json")
            build_combined_file(article_ids, args.output_dir, combined_output)
    
    finally:
        repository.close()


if __name__ == "__main__":
    main()
