"""News Radar HTTP services. Cloud Run IAM protects the API and worker."""
import base64
import hashlib
import json
import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import asynccontextmanager
from pathlib import Path
from collections import Counter

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware
from pydantic import BaseModel

from .analysis import FEEDS, article_id, canonical, feed_error_detail, fetch, refresh_analysis
from .demo import demo as demo_data
from .store import CloudStore, open_store

log = logging.getLogger("uvicorn.error")
WEB = Path(__file__).resolve().parents[1] / "web/dist"


def event(name, source, *, severity="INFO", **fields):
    # Cloud Run collects one JSON object per line. Never include remote text or URLs.
    print(json.dumps({"event": name, "source": source, "severity": severity, **fields}), flush=True)


def feed_failure(source, error, detail):
    fields = {}
    if isinstance(error, httpx.HTTPStatusError):
        response = error.response
        fields["http_status"] = response.status_code
        fields["redirects"] = len(response.history)
        # Record only recognized response signals, never arbitrary header values.
        headers = response.headers
        if headers.get("cf-mitigated") == "challenge":
            fields["response_hint"] = "cloudflare_challenge"
        elif "cf-ray" in headers:
            fields["response_hint"] = "cloudflare"
        elif "x-amz-cf-id" in headers:
            fields["response_hint"] = "cloudfront"
        elif headers.get("server", "").lower() == "akamaighost":
            fields["response_hint"] = "akamai"
    event("rss_fetch_errors", source, severity="WARNING", reason=detail, **fields)


class Collector:
    """Single process, single concurrent import. Cooldown also covers failed imports."""
    def __init__(self, store):
        self.store = store
        self.lock = threading.Lock()
        self.last = 0
        self.error_details = {}
        self.bankier_section = None
        self.retry_after = {}

    def fetch_source(self, pair):
        source, url = pair
        try:
            return fetch(pair)
        except httpx.HTTPStatusError as primary:
            if source != "Bankier" or primary.response.status_code != 403:
                raise
            # Only try the publisher's documented section feeds. Cool down failures
            # for the lifetime of this instance (up to one day).
            for section in ("finanse", "gielda", "firma", "waluty"):
                if self.retry_after.get(section, 0) > self.last:
                    continue
                try:
                    articles = fetch((source, f"https://www.bankier.pl/rss/{section}.xml"))
                except (httpx.HTTPError, ValueError, OSError, OverflowError) as err:
                    self.retry_after[section] = self.last + 86400
                    event("bankier_section", source, section=section, result=feed_error_detail(err))
                    continue
                self.bankier_section = section
                event("bankier_section", source, section=section, result="ok")
                return articles
            raise

    def collect(self):
        if not self.lock.acquire(blocking=False):
            raise HTTPException(409, "Trwa pobieranie wiadomości.")
        try:
            if time.time() - self.last < 60:
                raise HTTPException(429, "Odczekaj minutę między aktualizacjami.")
            self.last = int(time.time())
            self.bankier_section = None
            rows = {}
            failed = {}
            with ThreadPoolExecutor(max_workers=8) as pool:
                tasks = {pool.submit(self.fetch_source, pair): pair[0] for pair in FEEDS.items()}
                for task in as_completed(tasks):
                    try:
                        for article in task.result():
                            rows[article["url"]] = article
                    except (httpx.HTTPError, ValueError, OSError, OverflowError) as err:
                        source = tasks[task]
                        failed[source] = feed_error_detail(err)
                        if isinstance(self.store, CloudStore):
                            feed_failure(source, err, failed[source])
                        else:
                            log.warning("RSS %s: %s", source, failed[source])
            self.error_details = failed
            if not rows:
                raise HTTPException(503, "Kanały RSS są niedostępne. Spróbuj ponownie później.")
            if isinstance(self.store, CloudStore):
                for url in self.store.known_urls(rows):
                    rows.pop(url, None)
            count = self.store.submit(list(rows.values())) if rows else 0
            if isinstance(self.store, CloudStore):
                for url, row in rows.items():
                    event("articles_imported", row["source"], article_id=article_id(url))
                event("import_complete", "all", queued=count, failed_feeds=len(failed))
            return {"added": count, "queued": isinstance(self.store, CloudStore), "errors": sorted(failed),
                    "errorDetails": failed}
        finally:
            self.lock.release()


class PubSubMessage(BaseModel):
    data: str


class Push(BaseModel):
    message: PubSubMessage


def create_app(store=None, role=None):
    role = role or os.getenv("ROLE", "api")
    if role == "reader":
        from .reader import create_reader
        return create_reader(os.environ["API_ORIGIN"], WEB)
    store = store or open_store()
    cloud = isinstance(store, CloudStore)
    collector = Collector(store)

    @asynccontextmanager
    async def lifespan(app):
        stop = threading.Event()

        def run():
            while not stop.is_set():
                try:
                    collector.collect()
                except Exception:
                    log.exception("Błąd lokalnego importu")
                stop.wait(900)

        if not cloud and os.getenv("AUTO_IMPORT") == "1":
            threading.Thread(target=run, daemon=True).start()
        yield
        stop.set()

    app = FastAPI(title="News Radar", lifespan=lifespan)

    @app.get("/api/health")
    def health():
        return {"role": role, "cloud": cloud, "ok": True}

    if role == "worker":
        @app.post("/api/push")
        def push(envelope: Push):
            try:
                items = json.loads(base64.b64decode(envelope.message.data, validate=True))
                if not isinstance(items, list) or not 1 <= len(items) <= 25:
                    raise ValueError()
                for r in items:
                    if not (isinstance(r, dict) and r.keys() == {"title", "summary", "ts", "url", "source"}
                            and r["source"] in FEEDS and isinstance(r["ts"], int)
                            and all(isinstance(r[k], str) for k in ("title", "summary", "url"))
                            and r["url"] and canonical(r["url"]) == r["url"]):
                        raise ValueError()
            except (TypeError, ValueError, AttributeError) as err:
                raise HTTPException(400, "Błędna paczka RSS") from err
            store.persist(items)
            for item in items:
                event("articles_analyzed", item["source"], article_id=article_id(item["url"]))
            return {"processed": len(items)}

        return app
    if role != "api":
        raise RuntimeError("Unknown ROLE")

    app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=4)

    @app.post("/api/collect")
    def collect(request: Request):
        # Local requests must not be triggerable by a form on an unrelated website.
        if request.headers.get("sec-fetch-site", "none") not in {"same-origin", "none"}:
            raise HTTPException(403, "Wymagane to samo źródło żądania.")
        try:
            return collector.collect()
        except HTTPException as err:
            if err.status_code != 503:
                raise
            details = collector.error_details
            return JSONResponse(status_code=503, content={
                "detail": err.detail, "errors": sorted(details), "errorDetails": details,
            })

    @app.get("/api/news")
    def news(request: Request, demo: bool = False):
        # Apply the current taxonomy to older articles without rewriting either store.
        articles = demo_data() if demo else [refresh_analysis(row) for row in store.recent()]
        details = {} if demo else collector.error_details
        payload = {
            "articles": articles, "sources": list(FEEDS), "cloud": cloud, "demo": demo,
            "updated": (int(time.time()) if demo else collector.last) or
                       (articles[0]["ts"] if articles else 0),
            "errors": sorted(details), "errorDetails": details,
            "bankierSection": None if demo else collector.bankier_section,
        }
        if not cloud or demo:
            return payload
        # Include diagnostics and expiration-driven changes in the browser's validator.
        response = JSONResponse(content=payload)
        tag = 'W/"' + hashlib.sha256(response.body).hexdigest() + '"'
        headers = {"Cache-Control": "private, no-cache", "ETag": tag}
        if request.headers.get("if-none-match") == tag:
            return Response(status_code=304, headers={**headers, "Vary": "Accept-Encoding"})
        response.headers.update(headers)
        return response

    @app.get("/api/report")
    def report(demo: bool = False):
        if demo:
            return {"counts": dict(Counter(r["source"] for r in demo_data()).most_common()),
                    "engine": "Demo"}
        return store.report()

    if WEB.is_dir():
        app.mount("/", StaticFiles(directory=WEB, html=True), name="frontend")
    return app


app = create_app()

