"""Скрипт измерения метрик извлечения сущностей по пересечению URL."""
from __future__ import annotations

import argparse
import json
import logging
import os
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, Set

from tqdm import tqdm

BASIC_FIELDS = {
    "entities.persons.name",
    "entities.organizations.name",
    "entities.locations.name",
    "events.event_type",
}

EXTENDED_FIELDS = {
    "entities.persons.position",
    "entities.persons.role_in_story",
    "entities.persons.risk_types",
    "entities.organizations.org_type",
    "entities.organizations.country",
    "entities.organizations.risk_types",
    "entities.locations.country",
    "events.description",
    "events.date",
    "events.location",
    "events.participants_persons",
    "events.participants_organizations",
    "events.related_risk_types",
    "risks.risk_type",
    "risks.description",
    "risks.persons_involved",
    "risks.organizations_involved",
    "risks.events_related",
}

DEFAULT_GOLD_PATH = Path("dataset/final/all_annotations_by_url.json")
DEFAULT_OUTPUT_DIR = Path("dataset/metrics")


def setup_logging(level: str) -> None:
    """Настраивает базовое логирование на заданный уровень."""
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)s | %(message)s",
    )


def parse_args() -> argparse.Namespace:
    """Читает параметры командной строки."""
    parser = argparse.ArgumentParser(description="Оценка качества извлечения сущностей")
    parser.add_argument(
        "--pred",
        required=True,
        type=Path,
        help="JSON с разметкой тестируемой модели (ключи URL)",
    )
    parser.add_argument(
        "--gold",
        type=Path,
        default=DEFAULT_GOLD_PATH,
        help="JSON с эталонной разметкой (по умолчанию dataset/final/all_annotations_by_url.json)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Каталог для сохранения результатов (по умолчанию dataset/metrics)",
    )
    parser.add_argument(
        "--level",
        choices=["basic", "extended", "all"],
        default="all",
        help="Набор полей для расчёта метрик",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        help="Уровень логирования",
    )
    return parser.parse_args()


def load_annotations(path: Path) -> Dict[str, Any]:
    """Загружает словарь аннотаций из JSON-файла."""
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Файл {path} должен содержать JSON-объект с ключами URL")
    return data


def normalize_strings(values: Iterable[Any]) -> Set[str]:
    """Преобразует коллекцию значений в множество очищенных строк."""
    result: Set[str] = set()
    for value in values:
        if isinstance(value, str):
            trimmed = value.strip()
            if trimmed:
                result.add(trimmed)
    return result


def extract_values(article: Dict[str, Any], field: str) -> Set[str]:
    """Извлекает множество строк для указанного поля из структуры статьи."""
    entities = article.get("entities") or {}
    persons = entities.get("persons") or []
    organizations = entities.get("organizations") or []
    locations = entities.get("locations") or []
    events = article.get("events") or []
    risks = article.get("risks") or []

    values: list[str] = []

    if field == "entities.persons.name":
        values.extend(p.get("name") for p in persons if isinstance(p, dict))
    elif field == "entities.persons.position":
        values.extend(p.get("position") for p in persons if isinstance(p, dict))
    elif field == "entities.persons.role_in_story":
        values.extend(p.get("role_in_story") for p in persons if isinstance(p, dict))
    elif field == "entities.persons.risk_types":
        for person in persons:
            for value in person.get("risk_types") or []:
                values.append(value)
    elif field == "entities.organizations.name":
        values.extend(org.get("name") for org in organizations if isinstance(org, dict))
    elif field == "entities.organizations.org_type":
        values.extend(org.get("org_type") for org in organizations if isinstance(org, dict))
    elif field == "entities.organizations.country":
        values.extend(org.get("country") for org in organizations if isinstance(org, dict))
    elif field == "entities.organizations.risk_types":
        for org in organizations:
            for value in org.get("risk_types") or []:
                values.append(value)
    elif field == "entities.locations.name":
        values.extend(loc.get("name") for loc in locations if isinstance(loc, dict))
    elif field == "entities.locations.country":
        values.extend(loc.get("country") for loc in locations if isinstance(loc, dict))
    elif field == "events.event_type":
        values.extend(event.get("event_type") for event in events if isinstance(event, dict))
    elif field == "events.description":
        values.extend(event.get("description") for event in events if isinstance(event, dict))
    elif field == "events.date":
        values.extend(event.get("date") for event in events if isinstance(event, dict))
    elif field == "events.location":
        values.extend(event.get("location") for event in events if isinstance(event, dict))
    elif field == "events.participants_persons":
        for event in events:
            for value in event.get("participants_persons") or []:
                values.append(value)
    elif field == "events.participants_organizations":
        for event in events:
            for value in event.get("participants_organizations") or []:
                values.append(value)
    elif field == "events.related_risk_types":
        for event in events:
            for value in event.get("related_risk_types") or []:
                values.append(value)
    elif field == "risks.risk_type":
        values.extend(risk.get("risk_type") for risk in risks if isinstance(risk, dict))
    elif field == "risks.description":
        values.extend(risk.get("description") for risk in risks if isinstance(risk, dict))
    elif field == "risks.persons_involved":
        for risk in risks:
            for value in risk.get("persons_involved") or []:
                values.append(value)
    elif field == "risks.organizations_involved":
        for risk in risks:
            for value in risk.get("organizations_involved") or []:
                values.append(value)
    elif field == "risks.events_related":
        for risk in risks:
            for value in risk.get("events_related") or []:
                values.append(value)

    return normalize_strings(values)


def compute_metrics(tp: int, fp: int, fn: int) -> Dict[str, Any]:
    """Возвращает словарь с tp/fp/fn и производными метриками."""
    precision = tp / (tp + fp) if (tp + fp) > 0 else None
    recall = tp / (tp + fn) if (tp + fn) > 0 else None
    if precision is not None and recall is not None and (precision + recall) > 0:
        f1 = 2 * precision * recall / (precision + recall)
    else:
        f1 = None
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def main() -> None:
    """Выполняет сравнение аннотаций и сохраняет JSON с метриками."""
    args = parse_args()
    setup_logging(args.log_level)

    gold = load_annotations(args.gold)
    pred = load_annotations(args.pred)

    gold_urls = set(gold.keys())
    pred_urls = set(pred.keys())
    common_urls = gold_urls & pred_urls

    logging.info(f"Всего URL в gold: {len(gold_urls)}")
    logging.info(f"Всего URL в pred: {len(pred_urls)}")
    logging.info(f"Совпадающих URL: {len(common_urls)}")

    if not common_urls:
        logging.warning("Отсутствует пересечение URL, метрики будут пустыми")

    if args.level == "basic":
        fields = BASIC_FIELDS
    elif args.level == "extended":
        fields = EXTENDED_FIELDS
    else:
        fields = BASIC_FIELDS | EXTENDED_FIELDS

    counters: Dict[str, Dict[str, int]] = {
        field: {"tp": 0, "fp": 0, "fn": 0}
        for field in fields
    }

    for url in tqdm(common_urls, desc="Вычисление метрик", unit="url"):
        gold_article = gold[url]
        pred_article = pred[url]
        for field in fields:
            gold_values = extract_values(gold_article, field)
            pred_values = extract_values(pred_article, field)

            tp = len(gold_values & pred_values)
            fp = len(pred_values - gold_values)
            fn = len(gold_values - pred_values)

            counters[field]["tp"] += tp
            counters[field]["fp"] += fp
            counters[field]["fn"] += fn

    metrics = {field: compute_metrics(**counts) for field, counts in counters.items()}

    args.output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = args.output_dir / f"metrics_entities_{timestamp}.json"

    result = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "gold_path": str(args.gold),
        "pred_path": str(args.pred),
        "gold_url_count": len(gold_urls),
        "pred_url_count": len(pred_urls),
        "common_url_count": len(common_urls),
        "level": args.level,
        "metrics": metrics,
    }

    with output_path.open("w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    logging.info(f"Метрики сохранены в {output_path}")


if __name__ == "__main__":
    main()
