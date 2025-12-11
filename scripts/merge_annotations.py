"""Скрипт объединения аннотаций от chatgpt и gemini с помощью модели-судьи."""
from __future__ import annotations

import argparse
import json
import logging
import os
import time
from pathlib import Path
from typing import Any, Dict, Optional

from tqdm import tqdm

from annotate_articles import (
    Article,
    ArticleLoader,
    ArticleRepository,
    ArticleNotFoundError,
    load_api_client,
)

JUDGE_SYSTEM_PROMPT = """
You are a JSON-only adjudicator for ONE section of an Azerbaijani news article annotation.

The user message will contain:
- section_name: one of ["persons", "organizations", "locations", "events", "risks"];
- article metadata and full text (in Azerbaijani);
- Section A: JSON array for this section (from model A);
- Section B: JSON array for this section (from model B).

Your task:

1) Use ONLY the article text as ground truth.
   - Keep an item ONLY if it is clearly supported by the article.
   - If you are not sure, DROP it.
   - Do NOT invent new persons/organizations/locations/events/risks.

2) Compare Section A and Section B:
   - Merge overlapping items (same person, organization, location, event, risk).
   - Prefer the version that better matches the article text.
   - You MAY add missing fields if they are clearly present in the article.

3) De-duplicate:
   - Avoid duplicates.
   - evidence_sentences MUST be short fragments/sentences from the article text.

4) Risk labels (any field named risk_type):
   - MUST be one of:
     "corruption_bribery", "money_laundering", "fraud",
     "sanctions_fines", "legal_proceedings", "bankruptcy",
     "criminal_ties", "conflict_of_interest".
   - If another label cannot be mapped, DROP that item.

5) Schema per section_name:
   - persons: objects with name, position, role_in_story, risk_types (array), evidence_sentences (array).
   - organizations: objects with name, org_type, country, risk_types (array), evidence_sentences (array).
   - locations: objects with name, country, evidence_sentences (array).
   - events: objects with event_type, description, date, location, participants_persons (array),
     participants_organizations (array), related_risk_types (array), evidence_sentences (array).
   - risks: objects with risk_type, description, persons_involved (array), organizations_involved (array),
     events_related (array), evidence_sentences (array).

OUTPUT FORMAT (CRITICAL):
- Reply with ONE JSON array only (the merged section).
- The first non-whitespace character MUST be '['.
- The last non-whitespace character MUST be ']'.
- Do NOT wrap the array in an object.
- Do NOT add explanations or extra text.
- Use double quotes for all JSON keys and string values.
"""

DEFAULT_JUDGE_MODEL = os.environ.get("JUDGE_MODEL", "gemini-3-pro-preview")
MAX_TOKENS = 40000
REQUEST_TIMEOUT = 240
MAX_RETRIES = 3
RETRY_DELAY = 2.0
SECTION_NAMES = ["persons", "organizations", "locations", "events", "risks"]


def parse_args() -> argparse.Namespace:
    """Считывает аргументы командной строки для скрипта объединения аннотаций."""
    parser = argparse.ArgumentParser(description="Объединить аннотации через LLM-судью")
    parser.add_argument(
        "--ids-path",
        default="dataset/selected_article_ids.txt",
        help="Путь к файлу со списком ID",
    )
    parser.add_argument(
        "--dataset-dir",
        default="dataset",
        help="Каталог с данными",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Обработать только одну статью для проверки",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Обработать не более N статей",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        help="Уровень логирования",
    )
    parser.add_argument(
        "--skip-db",
        action="store_true",
        help="Не обращаться к базе, использовать только файловый кэш",
    )
    parser.add_argument(
        "--judge-model",
        default=DEFAULT_JUDGE_MODEL,
        help="Какую модель использовать в роли судьи",
    )
    return parser.parse_args()


def configure_logging(log_level: str, log_file: Path) -> None:
    """Настраивает вывод логов в консоль и файл."""
    log_file.parent.mkdir(parents=True, exist_ok=True)
    handlers = [logging.StreamHandler(), logging.FileHandler(log_file, encoding="utf-8")]
    logging.basicConfig(
        level=getattr(logging, log_level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=handlers,
    )


def load_article_ids(path: Path) -> list[int]:
    """Загружает список ID статей из файла."""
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
        raise RuntimeError(f"No article IDs found in {path}")
    return ids


def build_repository(args: argparse.Namespace) -> Optional[ArticleRepository]:
    """Создаёт подключение к базе данных при необходимости."""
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
    except Exception:
        logging.exception("Не удалось подключиться к Postgres, продолжаем без базы")
        return None


def load_annotation(path: Path) -> Dict[str, Any]:
    """Загружает JSON-аннотацию из файла."""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def build_section_prompt(
    article: Article,
    section_name: str,
    section_a: Any,
    section_b: Any,
) -> str:
    """Формирует пользовательский промпт для отдельной секции аннотации."""
    source = article.source or "null"
    category = article.category or "null"
    url = article.url or "null"
    title = article.title or "null"
    section_a_str = json.dumps(section_a, ensure_ascii=False)
    section_b_str = json.dumps(section_b, ensure_ascii=False)
    return (
        f"section_name: {section_name}\n\n"
        "Article metadata:\n"
        f"article_id: {article.article_id}\n"
        f"source: {source}\n"
        f"category: {category}\n"
        f"url: {url}\n"
        f"title: {title}\n\n"
        "Article text (Azerbaijani):\n"
        f"{article.text}\n\n"
        "Section A (JSON array):\n"
        f"{section_a_str}\n\n"
        "Section B (JSON array):\n"
        f"{section_b_str}\n\n"
        "Using ONLY the article text as the ground truth, merge Section A and Section B for the given section_name. "
        "Remove unsupported or hallucinated items, merge consistent ones, and return ONE final JSON array. "
        "Return ONLY the JSON array, without wrapping it in an object and without explanations."
    )


def parse_json_array(content: str) -> Optional[list[Any]]:
    """Извлекает JSON-массив из строки с возможными лишними обёртками."""
    content = (content or "").strip()
    if not content:
        return None
    try:
        parsed = json.loads(content)
        if isinstance(parsed, list):
            return parsed
    except Exception:
        pass
    start = content.find("[")
    end = content.rfind("]")
    if start != -1 and end != -1 and start < end:
        snippet = content[start : end + 1].strip()
        try:
            parsed = json.loads(snippet)
            if isinstance(parsed, list):
                return parsed
        except Exception:
            return None
    return None


def call_judge_for_section(
    client,
    model_name: str,
    article: Article,
    section_name: str,
    section_a: Any,
    section_b: Any,
) -> list[Dict[str, Any]]:
    """Запрашивает у LLM-судьи объединение одной секции и возвращает итоговый массив."""
    user_prompt = build_section_prompt(article, section_name, section_a, section_b)
    last_error: Optional[Exception] = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = client.chat.completions.create(
                model=model_name,
                messages=[
                    {"role": "system", "content": JUDGE_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.0,
                max_tokens=MAX_TOKENS,
                timeout=REQUEST_TIMEOUT,
            )
            content = response.choices[0].message.content or ""
            parsed = parse_json_array(content)
            if parsed is None:
                raise ValueError("Judge response is not a valid JSON array")
            return [item for item in parsed if isinstance(item, dict)]
        except Exception as exc:
            last_error = exc
            if attempt < MAX_RETRIES:
                logging.warning(
                    f"Секция {section_name} для статьи {article.article_id}: "
                    f"попытка {attempt}/{MAX_RETRIES} завершилась ошибкой ({exc}), повторяем"
                )
                time.sleep(RETRY_DELAY)
            else:
                logging.error(
                    f"Секция {section_name} для статьи {article.article_id}: "
                    f"исчерпаны {MAX_RETRIES} попыток ({exc})"
                )
    assert last_error is not None
    raise last_error


def merge_by_name(section_a: list[Any], section_b: list[Any]) -> list[Dict[str, Any]]:
    """Объединяет элементы, используя поле name как ключ."""
    merged: Dict[str, Dict[str, Any]] = {}
    for section in (section_a or [], section_b or []):
        for item in section or []:
            if not isinstance(item, dict):
                continue
            name = item.get("name")
            if not isinstance(name, str):
                continue
            key = name.strip()
            if not key:
                continue
            existing = merged.setdefault(key, item.copy())
            if existing is item:
                continue
            for field, value in item.items():
                if field not in existing or existing[field] in (None, "", [], {}):
                    existing[field] = value
    return list(merged.values())


def merge_events(events_a: list[Any], events_b: list[Any]) -> list[Dict[str, Any]]:
    """Объединяет события по типу, описанию, дате и месту."""
    merged: Dict[tuple[Any, ...], Dict[str, Any]] = {}
    for section in (events_a or [], events_b or []):
        for item in section or []:
            if not isinstance(item, dict):
                continue
            key = (
                item.get("event_type"),
                item.get("description"),
                item.get("date"),
                item.get("location"),
            )
            if key not in merged:
                merged[key] = item.copy()
            else:
                existing = merged[key]
                for field, value in item.items():
                    if field not in existing or existing[field] in (None, "", [], {}):
                        existing[field] = value
    return list(merged.values())


def merge_risks(risks_a: list[Any], risks_b: list[Any]) -> list[Dict[str, Any]]:
    """Объединяет риски по типу и описанию."""
    merged: Dict[tuple[Any, ...], Dict[str, Any]] = {}
    for section in (risks_a or [], risks_b or []):
        for item in section or []:
            if not isinstance(item, dict):
                continue
            key = (item.get("risk_type"), item.get("description"))
            if key not in merged:
                merged[key] = item.copy()
            else:
                existing = merged[key]
                for field, value in item.items():
                    if field not in existing or existing[field] in (None, "", [], {}):
                        existing[field] = value
    return list(merged.values())

    def merge_structs(
        list_a: list[Any],
        list_b: list[Any],
        key_builder,
    ) -> list[Dict[str, Any]]:
        merged: Dict[Any, Dict[str, Any]] = {}
        for items in (list_a or [], list_b or []):
            for item in items or []:
                if not isinstance(item, dict):
                    continue
                key = key_builder(item)
                if key not in merged:
                    merged[key] = item.copy()
                else:
                    existing = merged[key]
                    for field, value in item.items():
                        if field not in existing or existing[field] in (None, "", [], {}):
                            existing[field] = value
        return list(merged.values())

    events = merge_structs(
        ann_a.get("events"),
        ann_b.get("events"),
        lambda e: (
            e.get("event_type"),
            e.get("description"),
            e.get("date"),
            e.get("location"),
        ),
    )
    risks = merge_structs(
        ann_a.get("risks"),
        ann_b.get("risks"),
        lambda r: (r.get("risk_type"), r.get("description")),
    )

    result["events"] = events
    result["risks"] = risks
    return result


def parse_json_from_response(content: str) -> Optional[Dict[str, Any]]:
    content = (content or "").strip()
    if not content:
        return None

    try:
        return json.loads(content)
    except Exception:
        pass

    if "```" in content:
        parts = content.split("```")
        for part in parts:
            candidate = part.strip()
            if not candidate:
                continue
            lowered = candidate.lower()
            if lowered.startswith("json"):
                candidate = candidate[4:].strip()
            if candidate.startswith("{") and candidate.endswith("}"):
                try:
                    return json.loads(candidate)
                except Exception:
                    continue

    start = content.find("{")
    end = content.rfind("}")
    if start != -1 and end != -1 and start < end:
        snippet = content[start : end + 1].strip()
        try:
            return json.loads(snippet)
        except Exception:
            return None

    return None


def save_final_annotation(dataset_dir: Path, article_id: int, annotation: Dict[str, Any]) -> Path:
    """Сохраняет объединённую аннотацию для статьи и возвращает путь до файла."""
    final_dir = dataset_dir / "final"
    final_dir.mkdir(parents=True, exist_ok=True)
    target = final_dir / f"paper_{article_id}.json"
    with open(target, "w", encoding="utf-8") as f:
        json.dump(annotation, f, ensure_ascii=False, indent=2)
    return target


def update_entity_counts(stats: Dict[str, Any], annotation: Dict[str, Any]) -> None:
    """Суммирует количество сущностей и рисков для отчётной статистики."""
    entities = annotation.get("entities", {})
    stats["entity_counts"]["persons"] += len(entities.get("persons", []))
    stats["entity_counts"]["organizations"] += len(entities.get("organizations", []))
    stats["entity_counts"]["locations"] += len(entities.get("locations", []))
    stats["entity_counts"]["events"] += len(annotation.get("events", []))
    stats["entity_counts"]["risks"] += len(annotation.get("risks", []))


def main() -> None:
    """Основной сценарий: объединяет аннотации для всех статей."""
    args = parse_args()

    dataset_dir = Path(args.dataset_dir).resolve()
    logs_dir = dataset_dir / "logs"
    log_file = logs_dir / "merge_annotations.log"
    configure_logging(args.log_level, log_file)

    ids_path = Path(args.ids_path)
    article_ids = load_article_ids(ids_path)
    if args.dry_run:
        logging.info("Включён режим dry-run: аннотируем только одну статью")
        article_ids = article_ids[:1]
    if args.limit is not None:
        article_ids = article_ids[: args.limit]

    client = load_api_client()
    repository = build_repository(args)
    loader = ArticleLoader(dataset_dir, repository)

    stats: Dict[str, Any] = {
        "total_ids": len(article_ids),
        "attempted": 0,
        "successful": 0,
        "failed": 0,
        "skipped_existing": 0,
        "missing_input_annotations": 0,
        "used_fallback": 0,
        "section_fallbacks": {name: 0 for name in SECTION_NAMES},
        "entity_counts": {
            "persons": 0,
            "organizations": 0,
            "locations": 0,
            "events": 0,
            "risks": 0,
        },
    }

    chatgpt_dir = dataset_dir / "chatgpt"
    gemini_dir = dataset_dir / "gemini"

    final_dir = dataset_dir / "final"
    final_dir.mkdir(parents=True, exist_ok=True)

    for article_id in tqdm(article_ids, desc="Объединение аннотаций", unit="статья"):
        chatgpt_path = chatgpt_dir / f"paper_{article_id}.json"
        gemini_path = gemini_dir / f"paper_{article_id}.json"
        chatgpt_exists = chatgpt_path.exists()
        gemini_exists = gemini_path.exists()
        if not chatgpt_exists and not gemini_exists:
            logging.warning(
                f"Статья {article_id}: отсутствуют файлы аннотаций для chatgpt и gemini"
            )
            stats["missing_input_annotations"] += 1
            continue

        if not chatgpt_exists or not gemini_exists:
            logging.warning(
                f"Статья {article_id}: есть не все аннотации "
                f"(chatgpt={chatgpt_exists}, gemini={gemini_exists}), продолжаем с доступными"
            )
            stats["missing_input_annotations"] += 1

        final_path = final_dir / f"paper_{article_id}.json"
        if final_path.exists():
            logging.info(f"Статья {article_id}: итоговая аннотация уже существует, пропускаем")
            stats["skipped_existing"] += 1
            continue

        stats["attempted"] += 1

        try:
            article = loader.load(article_id)
            ann_a = load_annotation(chatgpt_path) if chatgpt_exists else {}
            ann_b = load_annotation(gemini_path) if gemini_exists else {}
        except (ArticleNotFoundError, OSError, json.JSONDecodeError):
            logging.exception(f"Статья {article_id}: ошибка загрузки входных данных")
            stats["failed"] += 1
            continue

        entities_a = (ann_a or {}).get("entities") or {}
        entities_b = (ann_b or {}).get("entities") or {}
        sections_input = {
            "persons": (entities_a.get("persons") or [], entities_b.get("persons") or []),
            "organizations": (
                entities_a.get("organizations") or [],
                entities_b.get("organizations") or [],
            ),
            "locations": (
                entities_a.get("locations") or [],
                entities_b.get("locations") or [],
            ),
            "events": (ann_a.get("events") or [], ann_b.get("events") or []),
            "risks": (ann_a.get("risks") or [], ann_b.get("risks") or []),
        }

        merged_sections: Dict[str, list[Dict[str, Any]]] = {}
        for section_name in SECTION_NAMES:
            section_a, section_b = sections_input[section_name]
            try:
                merged_sections[section_name] = call_judge_for_section(
                    client, args.judge_model, article, section_name, section_a, section_b
                )
            except Exception as exc:
                logging.error(
                    f"Статья {article_id}: секция {section_name} не обработана ({exc}), используем резервное объединение"
                )
                stats["used_fallback"] += 1
                stats["section_fallbacks"][section_name] += 1
                if section_name in {"persons", "organizations", "locations"}:
                    merged_sections[section_name] = merge_by_name(section_a, section_b)
                elif section_name == "events":
                    merged_sections[section_name] = merge_events(section_a, section_b)
                else:
                    merged_sections[section_name] = merge_risks(section_a, section_b)

        final_annotation = {
            "article_id": article.article_id,
            "language": (ann_a or {}).get("language")
            or (ann_b or {}).get("language")
            or "az",
            "source": article.source
            or (ann_a or {}).get("source")
            or (ann_b or {}).get("source"),
            "category": article.category
            or (ann_a or {}).get("category")
            or (ann_b or {}).get("category"),
            "url": article.url
            or (ann_a or {}).get("url")
            or (ann_b or {}).get("url"),
            "title": article.title
            or (ann_a or {}).get("title")
            or (ann_b or {}).get("title"),
            "entities": {
                "persons": merged_sections["persons"],
                "organizations": merged_sections["organizations"],
                "locations": merged_sections["locations"],
            },
            "events": merged_sections["events"],
            "risks": merged_sections["risks"],
        }

        try:
            save_final_annotation(dataset_dir, article_id, final_annotation)
            update_entity_counts(stats, final_annotation)
            stats["successful"] += 1
        except Exception:
            logging.exception(f"Статья {article_id}: ошибка сохранения финальной аннотации")
            stats["failed"] += 1

    metrics_path = dataset_dir / "metrics" / "merge_stats.json"
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    with open(metrics_path, "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)

    logging.info(
        f"Склейка завершена: всего={stats['total_ids']}, обработано={stats['attempted']}, "
        f"успешно={stats['successful']}, пропущено из-за существующих файлов={stats['skipped_existing']}, "
        f"частично/нет входных={stats['missing_input_annotations']}, ошибок={stats['failed']}, "
        f"фоллбеков={stats['used_fallback']}"
    )
    logging.info(f"Счётчики сущностей: {stats['entity_counts']}")
    logging.info(f"Секции с фоллбеком: {stats['section_fallbacks']}")

    if repository:
        repository.close()


if __name__ == "__main__":
    main()
