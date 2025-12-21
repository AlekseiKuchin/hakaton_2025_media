# NER Model Comparison Results

## Best Model: xlm-roberta-base (Strategy A)

**F1-Score: 65.73%**
- Precision: 62.00%
- Recall: 69.97%
- PER F1: 71.43%
- ORG F1: 64.52%
- Training time: 8 minutes (CPU)

## All Models Comparison

| Model | F1 Score | Notes |
|-------|----------|-------|
| xlm-roberta-base (fine-tuned) | 65.73% | Best overall, production ready |
| az→en + spaCy (fuzzy) | 34.06% | Good for persons (PER F1: 82%) |
| az→ru + DeepPavlov (fuzzy) | 27.89% | Not recommended |
| Direct AZ NER (wikiann) | 28.38% | Baseline |

## Training Details

**Dataset:**
- Train: 385 sentences, 508 entities
- Val: 82 sentences, 106 entities
- Test: 84 sentences, 111 entities

**Best checkpoint:** epoch 6 (models/xlm-roberta-ner/checkpoint-582)

## Usage

```python
from transformers import AutoModelForTokenClassification, AutoTokenizer, pipeline

model = AutoModelForTokenClassification.from_pretrained("models/xlm-roberta-ner/checkpoint-582")
tokenizer = AutoTokenizer.from_pretrained("models/xlm-roberta-ner/checkpoint-582")

ner = pipeline("ner", model=model, tokenizer=tokenizer, aggregation_strategy="simple")

text = "Prezident İlham Əliyev Bakıda görüş keçirdi."
results = ner(text)
print(results)
```
