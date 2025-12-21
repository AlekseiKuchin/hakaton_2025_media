from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


EntityType = Literal["PER", "ORG", "LOC"]


class ProcessTextRequest(BaseModel):
    text: str = Field(..., min_length=1)
    title: Optional[str] = None
    url: Optional[str] = None
    source: Optional[str] = None
    category: Optional[str] = None
    published_at: Optional[datetime] = None
    store: bool = True


class ExtractedEntity(BaseModel):
    name: str
    entity_type: EntityType
    confidence: float = Field(..., ge=0.0, le=1.0)
    start_char: Optional[int] = None
    end_char: Optional[int] = None


class ProcessTextResponse(BaseModel):
    article_id: Optional[int] = None
    url: Optional[str] = None
    entities: list[ExtractedEntity]


class ArticleOut(BaseModel):
    id: int
    source_name: Optional[str] = None
    category_code: Optional[str] = None
    url: str
    title: str
    text: str
    published_at: Optional[datetime] = None
    language: Optional[str] = None


class SearchResponse(BaseModel):
    total: int
    items: list[ArticleOut]

