"""Black-box verification against the private services in the current Terraform state."""
from subprocess import check_output
import json
import sys
import time

import httpx

url, project, region = sys.argv[1:]


def gcloud(*args):
    return check_output(["gcloud", *args], text=True).strip()


def run_scheduler():
    args = ("collect-news", "--location=" + region, "--project=" + project)

    def state():
        return json.loads(gcloud("scheduler", "jobs", "describe", *args,
                                 "--format=json(lastAttemptTime,status)"))

    before = state().get("lastAttemptTime")
    gcloud("scheduler", "jobs", "run", *args)
    print("Cloud Run prywatny. Wywołano harmonogram.", flush=True)
    # Provisioning a new regional scheduler can delay its first run by five minutes.
    for _ in range(36):
        time.sleep(8)
        result = state()
        if result.get("lastAttemptTime") not in (None, before):
            status = result.get("status", {})
            if status.get("code", 0):
                raise RuntimeError(f"Błąd Cloud Scheduler: {status}")
            return
    raise TimeoutError("Cloud Scheduler nie potwierdził nowego wykonania")


def check():
    for path in ("/", "/api/news"):
        status = httpx.get(url + path, timeout=30).status_code
        if status not in (401, 403):
            raise RuntimeError(f"Anonimowy GET {path} zwrócił HTTP {status}, oczekiwano 401 lub 403")
    identity = gcloud("auth", "print-identity-token")
    with httpx.Client(base_url=url, headers={"Authorization": "Bearer " + identity}, timeout=90) as client:
        for i in range(10):
            response = client.get("/api/news")
            if response.status_code != 403:
                break
            time.sleep(5)
        assert response.raise_for_status().json()["cloud"]
        assert 'id="root"' in client.get("/").raise_for_status().text
        assert client.get("/api/news?demo=true").raise_for_status().json()["articles"]
        assert client.get("/api/health").raise_for_status().json() == {"role": "api", "ok": True, "cloud": True}
        run_scheduler()
        for i in range(24):
            time.sleep(5)
            response = client.get("/api/news").raise_for_status()
            data = response.json()
            records = data["articles"]
            if not records:
                continue
            assert data["cloud"] and not data["demo"]
            assert len({r["id"] for r in records}) == len(records)
            result = client.get("/api/report").raise_for_status().json()
            counts = result["counts"]
            print(f"Firestore: {len(records)}, BigQuery: {sum(counts.values())}, źródła: {len(counts)}", flush=True)
            if result["engine"] == "BigQuery" and sum(counts.values()) >= len(records) and len(counts) >= 2:
                print("Niedostępne źródła:", data["errorDetails"])
                tag = response.headers["etag"]
                revalidated = client.get("/api/news", headers={"If-None-Match": tag})
                # A concurrent worker may have committed between requests.
                assert revalidated.status_code == 304 or (
                    revalidated.status_code == 200 and revalidated.headers["etag"] != tag)
                print("Rewalidacja HTTP:", revalidated.status_code, "Transfer:", response.num_bytes_downloaded)
                return
    raise RuntimeError("Brak zgodnych danych Firestore i BigQuery w czasie testu")


if __name__ == "__main__":
    check()

