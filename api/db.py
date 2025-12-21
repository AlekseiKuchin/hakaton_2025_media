from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

import psycopg2
from psycopg2.extensions import connection
from psycopg2.pool import ThreadedConnectionPool

from api.settings import Settings


def make_dsn(settings: Settings) -> str:
    return (
        f"dbname={settings.postgres_db} "
        f"user={settings.postgres_user} "
        f"password={settings.postgres_password} "
        f"host={settings.postgres_host} "
        f"port={settings.postgres_port}"
    )


def create_pool(settings: Settings) -> ThreadedConnectionPool:
    # FastAPI is async but we use sync psycopg2. A small pool is enough for prototype.
    return ThreadedConnectionPool(minconn=1, maxconn=10, dsn=make_dsn(settings))


@contextmanager
def get_conn(pool: ThreadedConnectionPool) -> Iterator[connection]:
    conn = pool.getconn()
    try:
        yield conn
    finally:
        pool.putconn(conn)


def ensure_schema(conn: connection) -> None:
    with conn.cursor() as cur:
        # articles table: created by crawler, but create here too for API-only runs
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS articles (
                id SERIAL PRIMARY KEY,
                source_name VARCHAR(255),
                category_code VARCHAR(255),
                url TEXT UNIQUE NOT NULL,
                title TEXT NOT NULL,
                text TEXT NOT NULL,
                published_at TIMESTAMP,
                language VARCHAR(10),
                created_at TIMESTAMP DEFAULT NOW(),
                updated_at TIMESTAMP DEFAULT NOW()
            );
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS entities (
                id SERIAL PRIMARY KEY,
                name TEXT NOT NULL,
                entity_type VARCHAR(10) NOT NULL,
                created_at TIMESTAMP DEFAULT NOW(),
                UNIQUE (name, entity_type)
            );
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS article_entities (
                article_id INT NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
                entity_id INT NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
                confidence DOUBLE PRECISION,
                start_char INT,
                end_char INT,
                created_at TIMESTAMP DEFAULT NOW(),
                PRIMARY KEY (article_id, entity_id, start_char, end_char)
            );
            """
        )

        cur.execute("CREATE INDEX IF NOT EXISTS idx_entities_name ON entities (name);")
        cur.execute(
            "CREATE INDEX IF NOT EXISTS idx_entities_type ON entities (entity_type);"
        )
        cur.execute(
            "CREATE INDEX IF NOT EXISTS idx_article_entities_article_id ON article_entities (article_id);"
        )
        cur.execute(
            "CREATE INDEX IF NOT EXISTS idx_articles_published_at ON articles (published_at);"
        )

    conn.commit()

