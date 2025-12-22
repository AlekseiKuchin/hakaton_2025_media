"""Aggregate final per-article annotations into a single JSON keyed by URL."""
from __future__ import annotations

import argparse
import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

from tqdm import tqdm  # type: ignore

DEFAULT_DATASET_DIR = Path("dataset")
DEFAULT_FINAL_DIR = DEFAULT_DATASET_DIR / "final"
DEFAULT_LOGS_DIR = DEFAULT_DATASET_DIR / "logs"
DEFAULT_METRICS_PATH = DEFAULT_DATASET_DIR / "metrics" / "combined_annotations_stats.json"
DEFAULT_OUTPUT_PATH = DEFAULT_FINAL_DIR / "all_annotations_by_url.json"
DEFAULT_IDS_PATH = DEFAULT_DATASET_DIR / "selected_article_ids.txt"


def parse_args() -> argparse.Namespace:
    """Читает параметры запуска утилиты агрегации."""
    parser = argparse.ArgumentParser(description="Собрать финальные аннотации по URL")
    parser.add_argument(
        "--dataset-dir",
        type=Path,
        default=DEFAULT_DATASET_DIR,
        help="Корневой каталог датасета (по умолчанию dataset)",
    )
    parser.add_argument(
        "--final-dir",
        type=Path,
        default=None,
        help="Каталог с файлами paper_{id}.json (по умолчанию <dataset-dir>/final)",
    )
    parser.add_argument(
        "--ids-path",
        type=Path,
        default=DEFAULT_IDS_PATH,
        help="Путь к selected_article_ids.txt",
    )
    parser.add_argument(
        "--use-glob",
        action="store_true",
        help="Брать список ID по наличию файлов, а не из списка",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Путь к результирующему JSON (по умолчанию dataset/final/all_annotations_by_url.json)",
    )
    parser.add_argument(
        "--stats-path",
        type=Path,
        default=None,
        help="Путь к файлу метрик (по умолчанию dataset/metrics/combined_annotations_stats.json)",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        help="Уровень логирования",
    )
    return parser.parse_args()


def configure_logging(logs_dir: Path, level: str) -> Path:
    """Настраивает логирование и возвращает путь к файлу логов."""
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_file = logs_dir / "combined_annotations.log"
    handlers = [logging.StreamHandler(), logging.FileHandler(log_file, encoding="utf-8")]
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=handlers,
    )
    return log_file


def load_article_ids(ids_path: Path) -> List[int]:
    """Загружает ID статей из текстового файла."""
    ids: List[int] = []
    if not ids_path.exists():
        logging.warning(f"Файл с ID {ids_path} не найден")
        return ids
    with ids_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                ids.append(int(line))
            except ValueError:
                logging.warning(f"Строка с ID повреждена и будет пропущена: {line}")
    return ids


def discover_ids_from_glob(final_dir: Path) -> List[int]:
    """Возвращает отсортированный список ID, найденных по файлам в каталоге final."""
    pattern = re.compile(r"paper_(\d+)\.json$")
    ids: List[int] = []
    if not final_dir.exists():
        return ids
    for entry in final_dir.iterdir():
        match = pattern.match(entry.name)
        if match:
            ids.append(int(match.group(1)))
    ids.sort()
    return ids


def load_final_annotation(final_dir: Path, article_id: int) -> Dict[str, Any]:
    """Читает финальную аннотацию одной статьи из JSON."""
    path = final_dir / f"paper_{article_id}.json"
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def aggregate_annotations(
    article_ids: List[int],
    final_dir: Path,
) -> Tuple[Dict[str, Any], Dict[str, int]]:
    """Проходит по финальным файлам, формирует словарь по URL и собирает метрики."""
    combined: Dict[str, Any] = {}
    stats = {
        "total_final_files": len(article_ids),
        "loaded_successfully": 0,
        "missing_url": 0,
        "duplicate_url": 0,
        "parse_error": 0,
        "missing_file": 0,
        "unique_urls": 0,
    }

    for article_id in tqdm(article_ids, desc="Агрегация финальных аннотаций", unit="статья"):
        final_path = final_dir / f"paper_{article_id}.json"
        if not final_path.exists():
            logging.warning(f"Статья {article_id}: не найден файл {final_path}")
            stats["missing_file"] += 1
            continue

        try:
            annotation = load_final_annotation(final_dir, article_id)
        except Exception:
            logging.exception(f"Статья {article_id}: не удалось загрузить/распарсить финальный JSON")
            stats["parse_error"] += 1
            continue

        stats["loaded_successfully"] += 1

        url = annotation.get("url")
        if not url or not isinstance(url, str):
            logging.warning(f"Статья {article_id}: отсутствует или некорректный URL")
            stats["missing_url"] += 1
            continue

        if url in combined:
            logging.warning(
                f"Статья {article_id}: обнаружен повторяющийся URL ({url}), сохраняем первую версию"
            )
            stats["duplicate_url"] += 1
            continue

        combined[url] = annotation

    stats["unique_urls"] = len(combined)
    return combined, stats


def main() -> None:
    """Точка входа: собирает аннотации и сохраняет агрегаты."""
    args = parse_args()

    dataset_dir = args.dataset_dir.resolve()
    final_dir = args.final_dir or (dataset_dir / "final")
    logs_dir = dataset_dir / "logs"
    metrics_path = args.stats_path or (dataset_dir / "metrics" / "combined_annotations_stats.json")
    output_path = args.output or (final_dir / "all_annotations_by_url.json")
    ids_path = args.ids_path

    configure_logging(logs_dir, args.log_level)

    if args.use_glob:
        article_ids = discover_ids_from_glob(final_dir)
    else:
        article_ids = load_article_ids(ids_path)
        if not article_ids:
            logging.info(f"Файл с ID пустой или отсутствует, переключаемся на обход каталога {final_dir}")
            article_ids = discover_ids_from_glob(final_dir)

    logging.info(f"Найдено {len(article_ids)} ID для агрегации")

    combined, stats = aggregate_annotations(article_ids, final_dir)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(combined, f, ensure_ascii=False, indent=2)

    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    with metrics_path.open("w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)

    logging.info(f"Объединённый JSON сохранён в {output_path}")
    logging.info(f"Метрики агрегации сохранены в {metrics_path}")
    logging.info(f"Итоговые показатели: {stats}")


if __name__ == "__main__":
    main()
