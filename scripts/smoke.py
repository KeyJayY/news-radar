"""Black-box verification against the private services in the current Terraform state."""
from subprocess import check_output
import sys
import time

import httpx

url, project, region = sys.argv[1:]


def gcloud(*args):
    return check_output(["gcloud", *args], text=True).strip()


def check():
    assert httpx.get(url + "/healthz", timeout=30).status_code in (401, 403), "Public API"
    identity = gcloud("auth", "print-identity-token")
    with httpx.Client(base_url=url, headers={"Authorization": "Bearer " + identity}, timeout=90) as client:
        for i in range(10):
            response = client.get("/healthz")
            if response.status_code != 403:
                break
            time.sleep(5)
        assert response.raise_for_status().json() == {"role": "api", "ok": True, "cloud": True}
        assert 'id="root"' in client.get("/").raise_for_status().text
        assert client.get("/api/news?demo=true").raise_for_status().json()["articles"]
        # Trigger the actual scheduler to exercise both OIDC boundaries.
        gcloud("scheduler", "jobs", "run", "collect-news", "--location=" + region, "--project=" + project)
        print("Cloud Run prywatny. Wywołano harmonogram.", flush=True)
        for i in range(24):
            time.sleep(5)
            data = client.get("/api/news").raise_for_status().json()
            records = data["articles"]
            if not records:
                continue
            assert data["cloud"] and not data["demo"]
            assert len({r["id"] for r in records}) == len(records)
            result = client.get("/api/report").raise_for_status().json()
            counts = result["counts"]
            print(f"Firestore: {len(records)}, BigQuery: {sum(counts.values())}, źródła: {len(counts)}", flush=True)
            if result["engine"] == "BigQuery" and sum(counts.values()) >= len(records) and len(counts) >= 2:
                return
    raise RuntimeError("Brak zgodnych danych Firestore i BigQuery w czasie testu")


if __name__ == "__main__":
    check()

