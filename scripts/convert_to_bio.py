"""Конвертация entity-level разметки в token-level BIO формат для NER."""
import json
import re
from pathlib import Path
from typing import List, Tuple


def tokenize_azerbaijani(text: str) -> List[str]:
    """Простая токенизация для азербайджанского языка."""
    # Разделяем по пробелам и пунктуации, сохраняя пунктуацию
    tokens = re.findall(r"\w+|[^\w\s]", text, re.UNICODE)
    return tokens


def find_entity_spans(sentence: str, entity_name: str) -> List[Tuple[int, int]]:
    """Находит все позиции сущности в предложении."""
    spans = []
    # Нормализуем для поиска
    sentence_lower = sentence.lower()
    entity_lower = entity_name.lower()

    # Ищем точные совпадения
    start = 0
    while True:
        pos = sentence_lower.find(entity_lower, start)
        if pos == -1:
            break
        # Проверяем границы слов
        end = pos + len(entity_lower)
        spans.append((pos, end))
        start = end

    return spans


def create_bio_tags(tokens: List[str], text: str, entities: List[Tuple[str, str]]) -> List[str]:
    """Создает BIO теги для токенов на основе сущностей.

    Args:
        tokens: Список токенов
        text: Исходный текст
        entities: Список (entity_name, entity_type)

    Returns:
        Список BIO тегов для каждого токена
    """
    tags = ["O"] * len(tokens)

    # Восстанавливаем позиции токенов в тексте
    token_positions = []
    current_pos = 0
    for token in tokens:
        # Находим токен в тексте начиная с current_pos
        pos = text.find(token, current_pos)
        if pos != -1:
            token_positions.append((pos, pos + len(token)))
            current_pos = pos + len(token)
        else:
            token_positions.append((current_pos, current_pos))

    # Для каждой сущности находим соответствующие токены
    for entity_name, entity_type in entities:
        spans = find_entity_spans(text, entity_name)

        for span_start, span_end in spans:
            is_first = True
            for i, (token_start, token_end) in enumerate(token_positions):
                # Проверяем пересечение токена с сущностью
                if token_start >= span_start and token_end <= span_end:
                    if is_first:
                        tags[i] = f"B-{entity_type}"
                        is_first = False
                    else:
                        tags[i] = f"I-{entity_type}"
                elif token_start < span_end and token_end > span_start:
                    # Частичное пересечение
                    if is_first:
                        tags[i] = f"B-{entity_type}"
                        is_first = False
                    else:
                        tags[i] = f"I-{entity_type}"

    return tags


def process_annotation_file(annotation_path: Path) -> List[Tuple[List[str], List[str]]]:
    """Обрабатывает один файл разметки и возвращает (tokens, tags) для каждого предложения."""
    with open(annotation_path, encoding="utf-8") as f:
        data = json.load(f)

    result = []

    # Собираем все предложения с сущностями
    sentence_entities = {}  # sentence -> [(entity_name, entity_type), ...]

    # Персоны (PER)
    for person in data["entities"].get("persons", []):
        name = person["name"]
        for sent in person.get("evidence_sentences", []):
            if sent not in sentence_entities:
                sentence_entities[sent] = []
            sentence_entities[sent].append((name, "PER"))

    # Организации (ORG)
    for org in data["entities"].get("organizations", []):
        name = org["name"]
        for sent in org.get("evidence_sentences", []):
            if sent not in sentence_entities:
                sentence_entities[sent] = []
            sentence_entities[sent].append((name, "ORG"))

    # Локации (LOC)
    for loc in data["entities"].get("locations", []):
        name = loc["name"]
        for sent in loc.get("evidence_sentences", []):
            if sent not in sentence_entities:
                sentence_entities[sent] = []
            sentence_entities[sent].append((name, "LOC"))

    # Создаем BIO разметку для каждого предложения
    for sentence, entities in sentence_entities.items():
        tokens = tokenize_azerbaijani(sentence)
        tags = create_bio_tags(tokens, sentence, entities)
        result.append((tokens, tags))

    return result


def convert_dataset_to_bio(input_dir: Path, output_dir: Path) -> None:
    """Конвертирует весь датасет в BIO формат."""
    output_dir.mkdir(parents=True, exist_ok=True)

    annotation_files = sorted(input_dir.glob("paper_*.json"))

    all_tokens = []
    all_tags = []

    total_sentences = 0
    total_entities = 0

    for file_path in annotation_files:
        print(f"Обработка {file_path.name}...")
        sentences = process_annotation_file(file_path)

        for tokens, tags in sentences:
            all_tokens.append(tokens)
            all_tags.append(tags)
            total_sentences += 1
            total_entities += sum(1 for tag in tags if tag.startswith("B-"))

    # Сохраняем в формате CoNLL
    output_file = output_dir / "ner_data.conll"
    with open(output_file, "w", encoding="utf-8") as f:
        for tokens, tags in zip(all_tokens, all_tags):
            for token, tag in zip(tokens, tags):
                f.write(f"{token}\t{tag}\n")
            f.write("\n")  # Пустая строка между предложениями

    # Сохраняем статистику
    stats = {
        "total_files": len(annotation_files),
        "total_sentences": total_sentences,
        "total_entities": total_entities,
        "total_tokens": sum(len(tokens) for tokens in all_tokens),
    }

    stats_file = output_dir / "bio_stats.json"
    with open(stats_file, "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)

    print(f"\n✅ Конвертация завершена!")
    print(f"📁 Файлов обработано: {stats['total_files']}")
    print(f"📝 Предложений: {stats['total_sentences']}")
    print(f"🏷️  Сущностей: {stats['total_entities']}")
    print(f"🔤 Токенов: {stats['total_tokens']}")
    print(f"💾 Сохранено в: {output_file}")


if __name__ == "__main__":
    input_dir = Path(__file__).parent.parent / "dataset" / "final"
    output_dir = Path(__file__).parent.parent / "dataset" / "bio_format"

    convert_dataset_to_bio(input_dir, output_dir)