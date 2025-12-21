import logging
import threading
from datetime import datetime
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from psycopg2.pool import ThreadedConnectionPool

from api.db import create_pool, ensure_schema, get_conn
from api.ner import NerError, extract_entities, load_model_or_raise
from api.repository import make_ingested_url, search_articles, store_entities, upsert_article
from api.schemas import ProcessTextRequest, ProcessTextResponse, SearchResponse
from api.settings import Settings, get_settings


def create_app() -> FastAPI:
    app = FastAPI(
        title="ClearPic AZ Media Monitoring API",
        version="0.1.0",
        description="Prototype API: ingest text, extract entities, store and search news in Postgres.",
    )
    logger = logging.getLogger("uvicorn.error")

    @app.on_event("startup")
    def _startup() -> None:
        settings = get_settings()
        pool = create_pool(settings)
        app.state.settings = settings
        app.state.db_pool = pool
        with get_conn(pool) as conn:
            ensure_schema(conn)
        print(
            f"[startup] NER model loading: backend={settings.model_backend} path={settings.model_path} "
            f"timeout={settings.model_load_timeout_seconds}s",
            flush=True,
        )
        exc_holder: list[BaseException] = []

        def _load() -> None:
            try:
                logger.info(
                    "Loading NER model (backend=%s, path=%s)...",
                    settings.model_backend,
                    settings.model_path,
                )
                load_model_or_raise(
                    backend=settings.model_backend,
                    model_path=settings.model_path,
                )
                logger.info("NER model loaded successfully.")
                print("[startup] NER model loaded successfully.", flush=True)
            except BaseException as exc:  # noqa: BLE001
                exc_holder.append(exc)

        t = threading.Thread(target=_load, daemon=True)
        t.start()
        t.join(timeout=settings.model_load_timeout_seconds)
        if t.is_alive():
            raise RuntimeError(
                f"NER model loading timed out after {settings.model_load_timeout_seconds}s "
                f"(backend={settings.model_backend}, path={settings.model_path})."
            )
        if exc_holder:
            print(f"[startup] NER model load failed: {exc_holder[0]!r}", flush=True)
            raise exc_holder[0]

    @app.on_event("shutdown")
    def _shutdown() -> None:
        pool: ThreadedConnectionPool = app.state.db_pool
        pool.closeall()

    def _pool_dep() -> ThreadedConnectionPool:
        return app.state.db_pool

    def _settings_dep() -> Settings:
        return app.state.settings

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/v1/process-text", response_model=ProcessTextResponse)
    def process_text(
        payload: ProcessTextRequest,
        pool: ThreadedConnectionPool = Depends(_pool_dep),
        settings: Settings = Depends(_settings_dep),
    ) -> ProcessTextResponse:
        url = payload.url or make_ingested_url(payload.text)
        title = payload.title or "Untitled"

        try:
            entities = extract_entities(
                text=payload.text,
                backend=settings.model_backend,
                model_path=settings.model_path,
            )
        except NerError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

        article_id: Optional[int] = None
        if payload.store:
            with get_conn(pool) as conn:
                article_id = upsert_article(
                    conn,
                    url=url,
                    title=title,
                    text=payload.text,
                    source_name=payload.source,
                    category_code=payload.category,
                    published_at=payload.published_at,
                    language="az",
                )
                if entities:
                    store_entities(conn, article_id=article_id, entities=entities)

        return ProcessTextResponse(article_id=article_id, url=url, entities=entities)

    @app.get("/v1/news/search", response_model=SearchResponse)
    def news_search(
        q: Optional[str] = Query(default=None, description="Substring search in title or text"),
        entity: Optional[str] = Query(default=None, description="Filter by entity name (ILIKE)"),
        entity_type: Optional[str] = Query(default=None, description="PER | ORG | LOC"),
        source: Optional[str] = Query(default=None, description="Exact source_name match"),
        date_from: Optional[datetime] = Query(default=None),
        date_to: Optional[datetime] = Query(default=None),
        limit: int = Query(default=20, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
        pool: ThreadedConnectionPool = Depends(_pool_dep),
    ) -> SearchResponse:
        if entity_type and entity_type not in {"PER", "ORG", "LOC"}:
            raise HTTPException(status_code=422, detail="entity_type must be PER, ORG or LOC")

        with get_conn(pool) as conn:
            total, items = search_articles(
                conn,
                q=q,
                entity=entity,
                entity_type=entity_type,
                source=source,
                date_from=date_from,
                date_to=date_to,
                limit=limit,
                offset=offset,
            )
        return SearchResponse(total=total, items=items)

    return app


app = create_app()

