"""Fine-tuning xlm-roberta-base для азербайджанского NER."""
import json
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import torch
from datasets import Dataset, DatasetDict
from seqeval.metrics import classification_report, f1_score, precision_score, recall_score
from transformers import (
    AutoModelForTokenClassification,
    AutoTokenizer,
    DataCollatorForTokenClassification,
    Trainer,
    TrainingArguments,
)


def load_conll_data(file_path: Path) -> List[Tuple[List[str], List[str]]]:
    """Загружает данные из CoNLL формата."""
    sentences = []
    current_tokens = []
    current_tags = []

    with open(file_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                if current_tokens:
                    sentences.append((current_tokens, current_tags))
                    current_tokens = []
                    current_tags = []
            else:
                token, tag = line.split("\t")
                current_tokens.append(token)
                current_tags.append(tag)

        if current_tokens:
            sentences.append((current_tokens, current_tags))

    return sentences


def prepare_dataset(data_dir: Path) -> DatasetDict:
    """Подготавливает датасет для обучения."""
    # Загружаем сплиты
    train_data = load_conll_data(data_dir / "train.conll")
    val_data = load_conll_data(data_dir / "val.conll")
    test_data = load_conll_data(data_dir / "test.conll")

    # Создаем список всех уникальных тегов
    all_tags = set()
    for _, tags in train_data + val_data + test_data:
        all_tags.update(tags)

    tag_list = sorted(all_tags)
    tag2id = {tag: idx for idx, tag in enumerate(tag_list)}
    id2tag = {idx: tag for tag, idx in tag2id.items()}

    # Преобразуем в формат для HuggingFace
    def create_dataset(data):
        return Dataset.from_dict(
            {
                "tokens": [tokens for tokens, _ in data],
                "ner_tags": [[tag2id[tag] for tag in tags] for _, tags in data],
            }
        )

    dataset = DatasetDict(
        {
            "train": create_dataset(train_data),
            "validation": create_dataset(val_data),
            "test": create_dataset(test_data),
        }
    )

    return dataset, tag_list, tag2id, id2tag


def tokenize_and_align_labels(examples, tokenizer, label_all_tokens=True):
    """Токенизация и выравнивание меток."""
    tokenized_inputs = tokenizer(
        examples["tokens"],
        truncation=True,
        is_split_into_words=True,
        padding=False,
        max_length=512,
    )

    labels = []
    for i, label in enumerate(examples["ner_tags"]):
        word_ids = tokenized_inputs.word_ids(batch_index=i)
        previous_word_idx = None
        label_ids = []
        for word_idx in word_ids:
            if word_idx is None:
                label_ids.append(-100)
            elif word_idx != previous_word_idx:
                label_ids.append(label[word_idx])
            else:
                label_ids.append(label[word_idx] if label_all_tokens else -100)
            previous_word_idx = word_idx
        labels.append(label_ids)

    tokenized_inputs["labels"] = labels
    return tokenized_inputs


def compute_metrics(pred, id2tag):
    """Вычисление метрик для NER."""
    if isinstance(pred, tuple) and len(pred) == 2:
        predictions, labels = pred
    else:
        predictions = getattr(pred, "predictions", None)
        labels = getattr(pred, "label_ids", None)
        if predictions is None or labels is None:
            raise ValueError("Unsupported prediction object format for compute_metrics()")

    predictions = np.argmax(predictions, axis=2)

    true_predictions = [
        [id2tag[p] for (p, l) in zip(prediction, label) if l != -100]
        for prediction, label in zip(predictions, labels)
    ]
    true_labels = [
        [id2tag[l] for (p, l) in zip(prediction, label) if l != -100]
        for prediction, label in zip(predictions, labels)
    ]

    # Общие метрики
    precision = precision_score(true_labels, true_predictions)
    recall = recall_score(true_labels, true_predictions)
    f1 = f1_score(true_labels, true_predictions)

    # Детальный отчет
    report = classification_report(true_labels, true_predictions, output_dict=True)

    # Извлекаем метрики для PER и ORG
    per_f1 = report.get("PER", {}).get("f1-score", 0.0)
    org_f1 = report.get("ORG", {}).get("f1-score", 0.0)

    return {
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "per_f1": per_f1,
        "org_f1": org_f1,
    }


def train_model(data_dir: Path, output_dir: Path, model_name="xlm-roberta-base"):
    """Обучение NER модели."""
    print(f"Начинаем обучение модели {model_name}")

    use_cuda = torch.cuda.is_available()
    device_name = torch.cuda.get_device_name(0) if use_cuda else "CPU"

    # Подготовка данных
    print("\n📊 Подготовка датасета...")
    dataset, tag_list, tag2id, id2tag = prepare_dataset(data_dir)

    print(f"  Тегов: {len(tag_list)}")
    print(f"  Train: {len(dataset['train'])} примеров")
    print(f"  Val: {len(dataset['validation'])} примеров")
    print(f"  Test: {len(dataset['test'])} примеров")

    # Загрузка токенизатора и модели
    print(f"\n Загрузка модели {model_name}...")
    tokenizer = AutoTokenizer.from_pretrained(model_name)
    model = AutoModelForTokenClassification.from_pretrained(
        model_name,
        num_labels=len(tag_list),
        id2label=id2tag,
        label2id=tag2id,
    )

    # Токенизация датасета
    print("\n Токенизация...")
    tokenized_dataset = dataset.map(
        lambda x: tokenize_and_align_labels(x, tokenizer),
        batched=True,
        remove_columns=dataset["train"].column_names,
    )

    # Настройка обучения (уменьшенный batch size для экономии памяти)
    training_args = TrainingArguments(
        output_dir=str(output_dir),
        eval_strategy="epoch",
        save_strategy="epoch",
        learning_rate=2e-5,
        per_device_train_batch_size=8 if use_cuda else 4,
        per_device_eval_batch_size=16 if use_cuda else 8,
        num_train_epochs=10,
        weight_decay=0.01,
        save_total_limit=2,
        load_best_model_at_end=True,
        metric_for_best_model="f1",
        greater_is_better=True,
        push_to_hub=False,
        logging_dir=str(output_dir / "logs"),
        logging_steps=10,
        report_to=["none"],
        use_cpu=not use_cuda,
        fp16=use_cuda,
    )

    data_collator = DataCollatorForTokenClassification(tokenizer)

    # Создание тренера
    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=tokenized_dataset["train"],
        eval_dataset=tokenized_dataset["validation"],
        tokenizer=tokenizer,
        data_collator=data_collator,
        compute_metrics=lambda pred: compute_metrics(pred, id2tag),
    )

    # Обучение
    print("\n Начинаем обучение...")
    trainer.train()

    # Оценка на тестовом наборе
    print("\n Оценка на тестовом наборе...")
    test_results = trainer.predict(tokenized_dataset["test"])
    test_metrics = compute_metrics(test_results, id2tag)

    # Сохранение результатов
    results = {
        "model_name": model_name,
        "test_metrics": test_metrics,
        "tag_list": tag_list,
    }

    results_file = output_dir / "test_results.json"
    with open(results_file, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    # Сохранение модели
    print(f"\n Сохранение модели в {output_dir}...")
    trainer.save_model(str(output_dir / "best_model"))
    tokenizer.save_pretrained(str(output_dir / "best_model"))

    # Вывод результатов
    print("\n" + "=" * 60)
    print("РЕЗУЛЬТАТЫ НА ТЕСТОВОМ НАБОРЕ:")
    print("=" * 60)
    print(f"  Precision: {test_metrics['precision']:.4f}")
    print(f"  Recall:    {test_metrics['recall']:.4f}")
    print(f"  F1:        {test_metrics['f1']:.4f}")
    print(f"\n  PER F1:    {test_metrics['per_f1']:.4f}")
    print(f"  ORG F1:    {test_metrics['org_f1']:.4f}")
    print("=" * 60)

    return test_metrics


if __name__ == "__main__":
    data_dir = Path(__file__).parent.parent / "dataset" / "splits"
    output_dir = Path(__file__).parent.parent / "models" / "xlm-roberta-ner"
    output_dir.mkdir(parents=True, exist_ok=True)

    train_model(data_dir, output_dir)
