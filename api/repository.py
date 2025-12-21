from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Optional

from psycopg2.extensions import connection

from api.schemas import ArticleOut, ExtractedEntity


def make_ingested_url(text: str) -> str:
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()  # nosec B303 (prototype)
    return f"ingested://{digest}"


def upsert_article(
    conn: connection,
    *,
    url: str,
    title: str,
    text: str,
    source_name: Optional[str],
    category_code: Optional[str],
    published_at: Optional[datetime],
    language: str = "az",
) -> int:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO articles (
                source_name, category_code, url, title, text, published_at, language
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (url) DO UPDATE SET
                source_name = COALESCE(EXCLUDED.source_name, articles.source_name),
                category_code = COALESCE(EXCLUDED.category_code, articles.category_code),
                title = EXCLUDED.title,
                text = EXCLUDED.text,
                published_at = COALESCE(EXCLUDED.published_at, articles.published_at),
                language = COALESCE(EXCLUDED.language, articles.language),
                updated_at = NOW()
            RETURNING id;
            """,
            (source_name, category_code, url, title, text, published_at, language),
        )
        row = cur.fetchone()
        assert row is not None
        article_id: int = row[0]
    conn.commit()
    return article_id


def ensure_entity(conn: connection, *, name: str, entity_type: str) -> int:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO entities (name, entity_type)
            VALUES (%s, %s)
            ON CONFLICT (name, entity_type) DO UPDATE SET
              name = EXCLUDED.name
            RETURNING id;
            """,
            (name, entity_type),
        )
        row = cur.fetchone()
        assert row is not None
        entity_id: int = row[0]
    conn.commit()
    return entity_id


def link_article_entity(
    conn: connection,
    *,
    article_id: int,
    entity_id: int,
    confidence: Optional[float],
    start_char: Optional[int],
    end_char: Optional[int],
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO article_entities (
                article_id, entity_id, confidence, start_char, end_char
            )
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT DO NOTHING;
            """,
            (article_id, entity_id, confidence, start_char, end_char),
        )
    conn.commit()


def store_entities(conn: connection, *, article_id: int, entities: list[ExtractedEntity]) -> None:
    for ent in entities:
        entity_id = ensure_entity(conn, name=ent.name, entity_type=ent.entity_type)
        link_article_entity(
            conn,
            article_id=article_id,
            entity_id=entity_id,
            confidence=ent.confidence,
            start_char=ent.start_char,
            end_char=ent.end_char,
        )


def search_articles(
    conn: connection,
    *,
    q: Optional[str],
    entity: Optional[str],
    entity_type: Optional[str],
    source: Optional[str],
    date_from: Optional[datetime],
    date_to: Optional[datetime],
    limit: int,
    offset: int,
) -> tuple[int, list[ArticleOut]]:
    where = []
    params: list[object] = []

    join = ""
    if entity or entity_type:
        join = """
            JOIN article_entities ae ON ae.article_id = a.id
            JOIN entities e ON e.id = ae.entity_id
        """
        if entity:
            where.append("e.name ILIKE %s")
            params.append(f"%{entity}%")
        if entity_type:
            where.append("e.entity_type = %s")
            params.append(entity_type)

    if q:
        where.append("(a.title ILIKE %s OR a.text ILIKE %s)")
        params.extend([f"%{q}%", f"%{q}%"])

    if source:
        where.append("a.source_name = %s")
        params.append(source)

    if date_from:
        where.append("a.published_at >= %s")
        params.append(date_from)
    if date_to:
        where.append("a.published_at <= %s")
        params.append(date_to)

    where_sql = ""
    if where:
        where_sql = "WHERE " + " AND ".join(where)

    # Count total (distinct because joins may duplicate)
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT COUNT(DISTINCT a.id)
            FROM articles a
            {join}
            {where_sql}
            """,
            params,
        )
        total = int(cur.fetchone()[0])

        cur.execute(
            f"""
            SELECT DISTINCT a.id, a.source_name, a.category_code, a.url, a.title, a.text, a.published_at, a.language
            FROM articles a
            {join}
            {where_sql}
            ORDER BY a.published_at DESC NULLS LAST, a.id DESC
            LIMIT %s OFFSET %s
            """,
            params + [limit, offset],
        )
        rows = cur.fetchall()

    items = [
        ArticleOut(
            id=r[0],
            source_name=r[1],
            category_code=r[2],
            url=r[3],
            title=r[4],
            text=r[5],
            published_at=r[6],
            language=r[7],
        )
        for r in rows
    ]
    return total, items

