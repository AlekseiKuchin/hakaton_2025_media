from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from api.schemas import ExtractedEntity


@dataclass(frozen=True)
class NerError(Exception):
    message: str

    def __str__(self) -> str:
        return self.message


def _normalize_entity_group(group: str) -> Optional[str]:
    # Try to map various HF label formats to PER/ORG/LOC.
    g = (group or "").upper().strip()
    if g in {"PER", "PERSON"}:
        return "PER"
    if g in {"ORG", "ORGANIZATION"}:
        return "ORG"
    if g in {"LOC", "LOCATION", "GPE"}:
        return "LOC"
    # Some token-classification heads may output like "B-PER" if not aggregated
    if g.endswith("-PER"):
        return "PER"
    if g.endswith("-ORG"):
        return "ORG"
    if g.endswith("-LOC"):
        return "LOC"
    return None


def extract_entities(
    *,
    text: str,
    backend: str,
    model_path: str,
) -> list[ExtractedEntity]:
    backend = (backend or "disabled").strip().lower()

    if backend == "mock":
        return []

    if backend == "disabled":
        raise NerError(
            "NER backend is disabled. Set MODEL_BACKEND=hf and provide MODEL_PATH (and install transformers/torch) to enable."
        )

    if backend != "hf":
        raise NerError(f"Unknown MODEL_BACKEND={backend!r}. Use one of: disabled, mock, hf.")

    try:
        from transformers import pipeline  # type: ignore
    except Exception as exc:  # pragma: no cover
        raise NerError(
            f"transformers is not installed ({exc}). Install transformers/torch or set MODEL_BACKEND=mock."
        ) from exc

    # Lazy pipeline init (module-level cache without global mutable types)
    # Note: simplest for prototype; can be replaced by explicit caching later.
    ner = pipeline("ner", model=model_path, aggregation_strategy="simple")
    raw: list[dict[str, Any]] = ner(text)

    out: list[ExtractedEntity] = []
    for item in raw:
        group = _normalize_entity_group(str(item.get("entity_group") or item.get("entity") or ""))
        if not group:
            continue
        name = str(item.get("word") or "").strip()
        if not name:
            continue
        out.append(
            ExtractedEntity(
                name=name,
                entity_type=group,  # type: ignore[arg-type]
                confidence=float(item.get("score") or 0.0),
                start_char=int(item["start"]) if "start" in item and item["start"] is not None else None,
                end_char=int(item["end"]) if "end" in item and item["end"] is not None else None,
            )
        )
    return out

