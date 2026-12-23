"""Public UI. Only two fixed GET requests can reach the private API."""
import hashlib
import threading
import time
from functools import cached_property
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import AuthorizedSession, Request as AuthRequest
from google.oauth2.id_token import fetch_id_token_credentials
from requests.exceptions import RequestException
from starlette.middleware.gzip import GZipMiddleware


class Reader:
    def __init__(self, origin):
        url = urlsplit(origin)
        if url.scheme != "https" or not url.netloc.endswith(".run.app") or url.netloc != url.hostname or url.path or url.query or url.fragment:
            raise ValueError("Expected the private Cloud Run origin")
        self.origin = origin
        self.cache = {}
        self.lock = threading.Lock()

    @cached_property
    def session(self):
        credentials = fetch_id_token_credentials(self.origin, request=AuthRequest())
        return AuthorizedSession(credentials)

    def read(self, kind, demo, request):
        # Four keys at most. Never forward a visitor's path, headers or query.
        key = (kind, demo)
        with self.lock:
            now = time.monotonic()
            if key not in self.cache or self.cache[key][0] <= now:
                try:
                    upstream = self.session.get(
                        self.origin + "/api/" + kind, params={"demo": str(demo).lower()},
                        allow_redirects=False, timeout=22)
                    if upstream.status_code != 200:
                        raise HTTPException(502, "Dane chwilowo niedostępne.")
                    payload = upstream.json()
                except (GoogleAuthError, RequestException, ValueError):
                    raise HTTPException(502, "Dane chwilowo niedostępne.") from None
                if kind == "news":
                    payload["readOnly"] = True
                body = JSONResponse(content=payload).body
                tag = 'W/"' + hashlib.sha256(body).hexdigest() + '"'
                self.cache[key] = (now + (30 if kind == "news" else 300), body, tag)
            _, body, tag = self.cache[key]
        headers = {"ETag": tag, "Cache-Control": "no-cache", "Vary": "Accept-Encoding"}
        if request.headers.get("if-none-match") == tag:
            return Response(status_code=304, headers=headers)
        return Response(body, media_type="application/json", headers=headers)


def create_reader(origin: str, web: Path):
    reader = Reader(origin)
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=4)

    @app.get("/api/news")
    def news(request: Request, demo: bool = False):
        return reader.read("news", demo, request)

    @app.get("/api/report")
    def report(request: Request, demo: bool = False):
        return reader.read("report", demo, request)

    if web.is_dir():
        app.mount("/", StaticFiles(directory=web, html=True), name="frontend")
    return app
