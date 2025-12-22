from __future__ import annotations

import os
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
    ner = load_model_or_raise(backend=backend, model_path=model_path)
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


_CACHED_BACKEND: Optional[str] = None
_CACHED_MODEL_PATH: Optional[str] = None
_CACHED_PIPELINE: Any = None


def load_model_or_raise(*, backend: str, model_path: str) -> Any:
    """Load and cache HuggingFace NER pipeline (fail-fast if unavailable)."""
    backend = (backend or "").strip().lower()
    if backend != "hf":
        raise NerError(f"Only MODEL_BACKEND='hf' is supported. Got {backend!r}.")

    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

    global _CACHED_BACKEND, _CACHED_MODEL_PATH, _CACHED_PIPELINE  # noqa: PLW0603
    if _CACHED_PIPELINE is not None and _CACHED_BACKEND == backend and _CACHED_MODEL_PATH == model_path:
        return _CACHED_PIPELINE

    try:
        from transformers import pipeline  # type: ignore
    except Exception as exc:  # pragma: no cover
        raise NerError(f"transformers is not installed: {exc}") from exc

    try:
        # Prefer snapshot_download for clearer errors and caching semantics.
        try:
            from huggingface_hub import snapshot_download  # type: ignore
            from huggingface_hub.utils import logging as hf_logging  # type: ignore

            hf_logging.set_verbosity_info()

            local_path = snapshot_download(repo_id=model_path)
            ner = pipeline("ner", model=local_path, aggregation_strategy="simple")
        except Exception:
            # Fallback: let transformers handle local paths / repo_id directly.
            ner = pipeline("ner", model=model_path, aggregation_strategy="simple")
    except Exception as exc:
        raise NerError(f"Failed to load HF model {model_path!r}: {exc}") from exc

    _CACHED_BACKEND = backend
    _CACHED_MODEL_PATH = model_path
    _CACHED_PIPELINE = ner
    return ner


