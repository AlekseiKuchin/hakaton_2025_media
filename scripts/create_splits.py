"""Создание train/val/test split для NER данных."""
import json
import random
from pathlib import Path
from typing import List, Tuple


def load_conll_data(file_path: Path) -> List[Tuple[List[str], List[str]]]:
    """Загружает данные из CoNLL формата."""
    sentences = []
    current_tokens = []
    current_tags = []

    with open(file_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                # Конец предложения
                if current_tokens:
                    sentences.append((current_tokens, current_tags))
                    current_tokens = []
                    current_tags = []
            else:
                token, tag = line.split("\t")
                current_tokens.append(token)
                current_tags.append(tag)

        # Последнее предложение
        if current_tokens:
            sentences.append((current_tokens, current_tags))

    return sentences


def save_conll_data(
    data: List[Tuple[List[str], List[str]]], file_path: Path
) -> None:
    """Сохраняет данные в CoNLL формат."""
    with open(file_path, "w", encoding="utf-8") as f:
        for tokens, tags in data:
            for token, tag in zip(tokens, tags):
                f.write(f"{token}\t{tag}\n")
            f.write("\n")


def create_splits(
    input_file: Path, output_dir: Path, train_ratio=0.7, val_ratio=0.15, seed=42
) -> None:
    """Создает train/val/test split."""
    output_dir.mkdir(parents=True, exist_ok=True)

    # Загружаем данные
    print(f"Загрузка данных из {input_file}...")
    sentences = load_conll_data(input_file)
    print(f"Загружено предложений: {len(sentences)}")

    # Перемешиваем с фиксированным seed
    random.seed(seed)
    random.shuffle(sentences)

    # Вычисляем размеры сплитов
    total = len(sentences)
    train_size = int(total * train_ratio)
    val_size = int(total * val_ratio)

    # Разделяем данные
    train_data = sentences[:train_size]
    val_data = sentences[train_size : train_size + val_size]
    test_data = sentences[train_size + val_size :]

    # Сохраняем сплиты
    train_file = output_dir / "train.conll"
    val_file = output_dir / "val.conll"
    test_file = output_dir / "test.conll"

    save_conll_data(train_data, train_file)
    save_conll_data(val_data, val_file)
    save_conll_data(test_data, test_file)

    # Статистика
    def count_entities(data):
        counts = {"PER": 0, "ORG": 0, "LOC": 0}
        for tokens, tags in data:
            for tag in tags:
                if tag.startswith("B-"):
                    entity_type = tag[2:]
                    if entity_type in counts:
                        counts[entity_type] += 1
        return counts

    train_entities = count_entities(train_data)
    val_entities = count_entities(val_data)
    test_entities = count_entities(test_data)

    stats = {
        "total_sentences": total,
        "train": {
            "sentences": len(train_data),
            "entities": train_entities,
        },
        "val": {
            "sentences": len(val_data),
            "entities": val_entities,
        },
        "test": {
            "sentences": len(test_data),
            "entities": test_entities,
        },
    }

    stats_file = output_dir / "split_stats.json"
    with open(stats_file, "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)

    print(f"\n✅ Разделение завершено!")
    print(f"\n📊 Статистика:")
    print(f"  Train: {len(train_data)} предложений, сущности: {train_entities}")
    print(f"  Val:   {len(val_data)} предложений, сущности: {val_entities}")
    print(f"  Test:  {len(test_data)} предложений, сущности: {test_entities}")
    print(f"\n💾 Файлы сохранены в: {output_dir}")


if __name__ == "__main__":
    input_file = Path(__file__).parent.parent / "dataset" / "bio_format" / "ner_data.conll"
    output_dir = Path(__file__).parent.parent / "dataset" / "splits"

    create_splits(input_file, output_dir)