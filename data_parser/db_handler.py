import hashlib
from datetime import datetime
from typing import Optional

import psycopg2
from psycopg2.extensions import connection
from psycopg2.extras import DictCursor

class DatabaseHandler:
    def __init__(self, db_config: dict):
        """
        Инициализация обработчика БД.
        db_config: словарь с параметрами подключения.
        """
        self.conn = self._get_conn(db_config)
        self.source_name = "report.az"

    def _get_conn(self, db_config: dict) -> connection:
        return psycopg2.connect(
            cursor_factory=DictCursor,
            **db_config
        )

    def calc_hash(self, text: str) -> str:
        norm = " ".join(text.strip().split())
        return hashlib.sha256(norm.encode("utf-8")).hexdigest()
    
    def create_table(self) -> None:
        """
        Создаём таблицу, если ранее не создана.
        """
        with self.conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS articles (
                    id SERIAL PRIMARY KEY,
                    source_name VARCHAR(255),
                    category_code VARCHAR(255),
                    url TEXT UNIQUE NOT NULL,
                    title TEXT NOT NULL,
                    text TEXT NOT NULL,
                    published_at TIMESTAMP,
                    language VARCHAR(10),
                    content_hash VARCHAR(64),
                    created_at TIMESTAMP DEFAULT NOW(),
                    updated_at TIMESTAMP DEFAULT NOW()
                );
                        """)
            self.conn.commit()

    def upsert_article(
        self,
        section_code: str,
        url: str,
        title: str,
        text: str,
        published_at: Optional[datetime],
    ) -> None:
        content_hash = self.calc_hash(text)
        with self.conn.cursor() as cur:
            cur.execute("""
                INSERT INTO articles (
                    source_name, category_code, url, title, text,
                    published_at, language, content_hash
                ) VALUES (%s, %s, %s, %s, %s, %s, 'az', %s)
                ON CONFLICT (url) DO UPDATE SET
                    title = EXCLUDED.title,
                    text = EXCLUDED.text,
                    published_at = COALESCE(EXCLUDED.published_at, articles.published_at),
                    content_hash = EXCLUDED.content_hash,
                    updated_at = NOW()
            """, (self.source_name, section_code, url, title, text, published_at, content_hash))
            print(f"✓ Вставлено/обновлено: {cur.rowcount} строк(а)")
        self.conn.commit()

    def close(self) -> None:
        """Закрытие соединения с БД."""
        self.conn.close()