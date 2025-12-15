"""Тестирование обученной NER модели на новых текстах."""
from pathlib import Path

from transformers import AutoModelForTokenClassification, AutoTokenizer, pipeline


def test_ner_model(model_path: Path, text: str):
    """Тестирует NER модель на тексте."""
    print(f"\n🤖 Загрузка модели из {model_path}...")

    # Загрузка модели и токенизатора
    tokenizer = AutoTokenizer.from_pretrained(model_path)
    model = AutoModelForTokenClassification.from_pretrained(model_path)

    # Создание NER pipeline
    ner_pipeline = pipeline(
        "ner",
        model=model,
        tokenizer=tokenizer,
        aggregation_strategy="simple",  # Объединяет B- и I- теги
    )

    print(f"\n📝 Исходный текст:")
    print(text)

    # Выполнение NER
    results = ner_pipeline(text)

    print(f"\n🏷️  Найденные сущности:")
    print("-" * 80)

    if not results:
        print("  (Сущности не найдены)")
    else:
        for entity in results:
            entity_type = entity["entity_group"]
            word = entity["word"]
            score = entity["score"]
            print(f"  {entity_type:5s} | {word:30s} | confidence: {score:.4f}")

    return results


def main():
    """Демонстрация работы модели на примерах."""
    # Путь к лучшей модели
    model_path = Path(__file__).parent.parent / "models" / "xlm-roberta-ner" / "checkpoint-582"

    # Примеры текстов из азербайджанских новостей
    examples = [
        """Prezident İlham Əliyev "Rəqəmsal iqtisadiyyatın inkişafına dair 2026–2029-cu illər
        üçün Strategiya"nın təsdiq edilməsi haqqında sərəncam imzalayıb.""",
        """Nazirlər Kabineti Strategiyada nəzərdə tutulmuş tədbirlərin əlaqələndirilməsini və
        icrasına nəzarəti həyata keçirməlidir.""",
        """Maliyyə Nazirliyi və İqtisadiyyat Nazirliyi Strategiyada nəzərdə tutulmuş tədbirlərin
        maliyyələşdirilməsi məqsədilə hər il dövlət büdcəsi layihəsinin tərtibi prosesində
        zəruri maliyyə vəsaitinin nəzərdə tutulması üçün müvafiq tədbirlər görməlidir.""",
        """Azərbaycanda rəqəmsal iqtisadiyyatın inkişafına dair Strategiya təsdiqlənib.""",
    ]

    print("=" * 80)
    print("🎯 ТЕСТИРОВАНИЕ NER МОДЕЛИ (xlm-roberta-base)")
    print("=" * 80)

    for i, text in enumerate(examples, 1):
        print(f"\n{'='*80}")
        print(f"Пример {i}/{len(examples)}")
        print("=" * 80)
        test_ner_model(model_path, text.strip())

    print(f"\n{'='*80}")
    print("✅ Тестирование завершено!")
    print("=" * 80)


if __name__ == "__main__":
    main()
