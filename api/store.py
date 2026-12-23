import base64
import json
import os
import sqlite3
import threading
import time
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import cached_property
from pathlib import Path

from .analysis import analyze, article_id

WEEK = 7 * 86400
LIMIT = 1500


class LocalStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(exist_ok=True, parents=True)
        with self.connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS article(id TEXT PRIMARY KEY, ts INTEGER, data TEXT)")

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        try:
            with db:
                yield db
        finally:
            db.close()

    def recent(self):
        with self.connect() as db:
            return [json.loads(r[0]) for r in db.execute(
                "SELECT data FROM article WHERE ts>=? ORDER BY ts DESC,id LIMIT ?",
                (time.time() - WEEK, LIMIT))]

    def submit(self, items):
        rows = [analyze(x) for x in items]
        with self.connect() as db:
            db.execute("DELETE FROM article WHERE ts<?", (time.time() - WEEK,))
            before = db.total_changes
            db.executemany("INSERT OR IGNORE INTO article VALUES (?,?,?)",
                           [(r["id"], r["ts"], json.dumps(r, ensure_ascii=False)) for r in rows])
            return db.total_changes - before

    def report(self):
        with self.connect() as db:
            amounts = Counter(json.loads(r[0])["source"] for r in db.execute(
                "SELECT data FROM article WHERE ts>=?", (time.time() - WEEK,)))
        return {"engine": "SQLite", "counts": dict(amounts.most_common())}


class CloudStore:
    def __init__(self, project):
        self.project = project
        self._snapshot_lock = threading.Lock()
        self._version = None
        self._snapshot = []
        self._cached_at = 0

    @cached_property
    def db(self):
        from google.cloud import firestore
        return firestore.Client(project=self.project)

    @cached_property
    def articles(self):
        return self.db.collection("articles")

    @cached_property
    def http(self):
        import google.auth
        from google.auth.transport.requests import AuthorizedSession
        creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        return AuthorizedSession(creds)

    def post(self, url, data):
        response = self.http.post(url, json=data, timeout=25)
        response.raise_for_status()
        return response.json()

    def known_urls(self, urls):
        """Check only the feed candidates, including those outside the dashboard limit."""
        candidates = {article_id(url): url for url in urls}
        if not candidates:
            return set()
        refs = [self.articles.document(key) for key in candidates]
        cutoff = int(time.time()) - WEEK
        # BatchGet may return missing documents and does not guarantee request order.
        return {candidates[doc.id] for doc in self.db.get_all(refs, field_paths=["ts"])
                if doc is not None and doc.exists and doc.to_dict().get("ts", 0) >= cutoff}

    def recent(self):
        from google.cloud.firestore_v1.base_query import FieldFilter
        with self._snapshot_lock:
            # Read the marker first. A worker committing during the query invalidates
            # this snapshot on the next poll, even if its articles have older dates.
            version = self.db.document("metadata/news").get().update_time
            now = int(time.time())
            cutoff = now - WEEK
            if version is None or version != self._version or now - self._cached_at >= 900:
                query = self.articles.where(filter=FieldFilter("ts", ">=", cutoff))
                docs = query.order_by("ts", direction="DESCENDING").limit(LIMIT).stream()
                self._snapshot = [{k: v for k, v in doc.to_dict().items() if k != "expires"}
                                  for doc in docs]
                self._version = version
                self._cached_at = now
            return [r for r in self._snapshot if r["ts"] >= cutoff]

    def submit(self, items):
        messages = [{"data": base64.b64encode(json.dumps(items[i:i+25]).encode()).decode()}
                    for i in range(0, len(items), 25)]
        self.post(f"https://pubsub.googleapis.com/v1/projects/{self.project}/topics/news:publish",
                  {"messages": messages})
        return len(items)

    def persist(self, items):
        from google.cloud.firestore import SERVER_TIMESTAMP
        # Pub/Sub is at-least-once. Stable document IDs and COUNT DISTINCT keep retries idempotent.
        batch = self.db.batch()
        rows = []
        records = [analyze(item) for item in items]
        if os.getenv("USE_VERTEX") == "1":
            from .vertex import enrich
            # A redelivery after a successful Firestore write only needs BigQuery.
            refs = [self.articles.document(r["id"]) for r in records]
            saved = {d.id for d in self.db.get_all(refs, field_paths=["ts"])
                     if d is not None and d.exists and d.to_dict()["ts"] >= time.time() - WEEK}
            fresh = [r for r in records if r["id"] not in saved]
            if fresh:
                enrich(self, fresh)
        else:
            fresh = records
        for r in fresh:
            batch.set(self.articles.document(r["id"]), {
                **r, "expires": datetime.fromtimestamp(r["ts"] + WEEK, timezone.utc)})
        for r in records:
            rows.append({"insertId": r["id"], "json": {
                "article_id": r["id"], "source": r["source"], "ts": r["ts"]}})
        # No reader can observe a new cache version without the corresponding writes.
        batch.set(self.db.document("metadata/news"), {"updated": SERVER_TIMESTAMP})
        batch.commit()
        data = self.post(f"https://bigquery.googleapis.com/bigquery/v2/projects/{self.project}"
                         "/datasets/radar/tables/events/insertAll", {"rows": rows})
        if data.get("insertErrors"):
            raise RuntimeError("BigQuery odrzuciło wiersze")

    def report(self):
        query = """SELECT source, COUNT(DISTINCT article_id) AS n FROM radar.events
                   WHERE ts >= UNIX_SECONDS(CURRENT_TIMESTAMP()) - 604800
                   GROUP BY source ORDER BY n DESC"""
        result = self.post(f"https://bigquery.googleapis.com/bigquery/v2/projects/{self.project}/queries",
                           {"query": query, "useLegacySql": False, "location": os.environ["REGION"],
                            "maximumBytesBilled": "20971520", "timeoutMs": 15000})
        if not result.get("jobComplete"):
            raise TimeoutError("Raport w toku")
        return {"engine": "BigQuery", "counts": {r["f"][0]["v"]: int(r["f"][1]["v"])
                                               for r in result.get("rows", [])}}


def open_store():
    project = os.getenv("RADAR_PROJECT")
    return CloudStore(project) if project else LocalStore(os.getenv("RADAR_DB", ".local/news.sqlite"))

