# University project for the Google Cloud Platform course — News Radar

News Radar compares coverage across 15 Polish news feeds and classifies articles into 18 topics. Pick a topic to see how coverage has changed, compare headlines across publishers, and follow keywords that matter to you.

[Architecture and C4 diagrams](docs/architektura.md) · [Five-minute demo](docs/pokaz.md) · [Test results](docs/testy.md) · [Cost estimates](docs/costs.md) · [Terraform](infra/)

![News Radar dashboard showing publication volume, topics and sentiment in demo mode](docs/panel.png)

## Run locally

Install Python 3.13, Node.js 24 or 25 with npm, and Make. Run these commands from the repository root.

```bash
make setup
make dev
```

Open the [live dashboard](http://127.0.0.1:8080/) or the [demo dashboard](http://127.0.0.1:8080/?demo=true). The first import takes a few seconds. The server stores articles in SQLite and fetches feeds every 15 minutes. An active browser tab checks the API every 90 seconds. Press Ctrl+C to stop the server.

| Command | Purpose |
| --- | --- |
| `make demo` | Start the server without scheduled imports. Select **Demo** for 720 synthetic articles generated in memory. This works offline after setup. |
| `make import` | Fetch the feeds once. See [the source list and classification rules](api/analysis.py). |
| `make dev PORT=8090` | Serve the dashboard on a different port. |
| `cd web && npm run dev` | Start Vite for frontend development in a second terminal. Vite forwards API requests to port 8080. |

## Explore the dashboard

The interface and news feeds are in Polish. The labels below match what you see on screen.

| Feature | How to use it |
| --- | --- |
| Overview (*Przegląd*) | Switch between 6 hours, 24 hours and 7 days. The stacked chart counts each article once under its primary topic. The two most common primary topics have their own bands. The third band groups the rest. Choose *Do wiadomości* to jump to the headlines. Select a series to hide it. Hover over the chart or focus it and use the arrow keys to inspect an interval. |
| Topic ranking (*Popularne tematy*) | Each topic counts all matching articles, including those where it is secondary. Switch from publication count (*Publikacje*) to change (*Zmiana*). In a 24-hour window, +8 means the latest 12 hours had eight more articles than the previous 12. Select a topic to open its articles. Choose *Wszystkie tematy* to see every topic with articles in the selected time window. |
| Tone (*Ton wiadomości*) | Hover over a segment to see the number of articles. Select a segment or its legend entry to open the corresponding headlines. Percentages describe the articles in the selected window. |
| News (*Wiadomości*) | Select a topic (*Temat*) and optionally a second one (*Drugi temat*) to see articles matching both. You can also search or filter by publisher and sentiment. Closing the filter menu preserves the selection. Use *Wyczyść filtry* to reset it. Open a headline to compare related stories or visit the original article. |
| Watchlist (*Obserwowane*) and bookmarks (*Zapisane*) | Track keywords and save articles. The browser stores these preferences in localStorage for each origin. |
| Source report (*Raport źródeł*) | Compare article counts by publisher over seven days. The report uses SQLite locally and BigQuery on Google Cloud. |

An article can have one primary topic and up to two additional topics. For example, a story about a French presidential election appears in both *Polityka* and *Świat*. Selecting both topics shows their intersection. Topic counts can add up to more than the number of articles. Publication volume, sentiment and source reports count each article only once.

In Google Cloud, the private worker sends the public RSS title, summary and a batch index to [Gemini 3.1 Flash-Lite](api/vertex.py) through the global Vertex AI endpoint. The worker validates the topic list, tone and short Polish explanation before saving them. Open an article to see how its tone was assigned. The model can misinterpret a headline.

Local imports, fictional demo data and older records use [Polish language rules](api/analysis.py). These rules also take over if Gemini fails or the worker cannot reserve enough budget. Reading, filtering and refreshing the dashboard never call Gemini.

Each import retrieves up to 25 articles per feed. If a feed fails, the dashboard shows the publisher and an HTTP status or error category. The remaining feeds continue to update. Publisher marks are local abbreviations and work offline. The first import only covers entries still available in the feeds. The dashboard displays up to 1,500 articles from the past week. Tracking parameters are removed before the URL is used to identify an article. Headline similarity uses shared words. If Bankier returns HTTP 403, the collector checks official section feeds and identifies any limited coverage in the dashboard.

## Deploy to Google Cloud

Terraform creates a dedicated project with a random suffix. You need Terraform 1.7 or later, the Google Cloud CLI, permission to create and delete projects, and permission to link a project to the selected billing account. Install the proxy component with `gcloud components install cloud-run-proxy` if needed.

The deployment script uses a separate CLI profile in `.local/gcloud`. It also detects a CLI installation in `.local/google-cloud-sdk`. Cloud Build builds the container image remotely.

**Both `make up` and `make down` apply changes without another confirmation.** Keep `.env` and `infra/terraform.tfstate` on the same machine until cleanup finishes. Reserve this project for News Radar. Teardown deletes the entire project and its data.

1. Copy `.env.example` to `.env` on first use. Enter your Google account email, billing account ID and optional organization ID. Check the balance and expiration date under **Billing → Credits**.
2. Run `make login` and choose the matching Google account in the browser. Run `make plan` to preview the first stage.
3. Run `make up`. Terraform creates the project, enables APIs and provisions the image registry. After Cloud Build publishes the image, Terraform deploys the private API, worker, Pub/Sub subscription and scheduled job. The optional public dashboard runs as a third Cloud Run service.
4. Run `make cloud-test`. The test checks that anonymous requests are denied, invokes the actual Cloud Scheduler job and compares results from Firestore and BigQuery.
5. Run `make proxy` and open the [private dashboard](http://127.0.0.1:8081/). Press Ctrl+C to stop the proxy. The import schedule remains active.
6. **Run `make down` after the demo.** Terraform deletes the database together with its time-to-live policy. When teardown finishes, `terraform -chdir=infra state list` should return no resources.

If a build or deployment fails, run `make down` to remove partial resources or fix the problem and retry `make up` from the same directory.

### Public read-only dashboard

Set `TF_VAR_public_dashboard=true` in the local `.env` and run `make up`. Open the HTTPS address from `terraform -chdir=infra output -raw public_url` directly in any browser. Visitors can read the news, view reports and use Demo mode. The refresh button reloads existing data. The [reader](api/reader.py) serves the frontend and accepts only news and report queries. It caches the two responses separately for 30 seconds and five minutes. The browser stores bookmarks and keyword preferences locally for each origin.

The API and worker still require IAM. Use `make proxy` to trigger an import manually. Set `TF_VAR_public_dashboard=false` and run `make up` to remove public access while keeping the private services. Use `make down` for full cleanup.

### Application monitoring

Open the `monitoring_url` from `make status` with your Google Cloud account. The **News Radar | Feed processing** dashboard groups events by publisher in intervals of at least 15 minutes. [Terraform](infra/monitoring.tf) creates the dashboard and three user-defined log-based counters.

| Metric | What adds one event |
| --- | --- |
| `articles_imported` | The collector publishes one new article to Pub/Sub after filtering known URLs. |
| `articles_analyzed` | The worker completes both Firestore and BigQuery writes for an article. A successful redelivery can count again. |
| `rss_fetch_errors` | One feed fails during collection after any applicable retries. |

These are processing counts. The source report uses distinct article IDs. An import with no new articles produces a summary log and no article events. Graphs may take several minutes to update. Demo data does not generate pipeline events.

In **Logs Explorer**, use this filter to inspect the application events behind the charts and the summary of each successful import.

```text
resource.type="cloud_run_revision"
(resource.labels.service_name="news-api" OR resource.labels.service_name="news-worker")
jsonPayload.event:*
```

For a failed feed, inspect `jsonPayload.source`, `reason` and, when available, `http_status`. A response hint can identify a delivery network without establishing why it denied access. Article events carry a hashed ID so you can follow an article across services without logging its URL or content.

### Services and cost controls

| Service | Role and limits |
| --- | --- |
| Cloud Run | Hosts the API with the web client and a separate analysis worker. Both require IAM authentication. The optional reader accepts anonymous HTTPS requests. Each service runs with 0–1 instances, 1 CPU and 512 MiB of memory. |
| Cloud Scheduler | Triggers one import every 15 minutes using OIDC. |
| Pub/Sub | Delivers batches of up to 25 articles. Retries failed deliveries and retains messages for one hour. |
| Vertex AI | Classifies new articles in batches. The worker checks estimated usage against $0.15 per UTC day and $5 per project. |
| Firestore | Stores articles with an expiration time seven days after publication. TTL deletion runs asynchronously. The model budget document persists for the life of the project. |
| BigQuery | Counts distinct article IDs. Daily partitions expire after eight days. Each report limits billable bytes to 20 MiB. |
| Cloud Build and Artifact Registry | Builds have a 10-minute timeout. Registry cleanup keeps the two newest images and removes older versions after a day. |
| Cloud Storage | Stages source archives in a private bucket. Objects expire after a day. Terraform deletes remaining objects with the bucket. |
| Cloud Logging and Monitoring | Structured application events feed three counters. The only custom metric label is the publisher, drawn from the configured feeds. |

The dashboard checks a single Firestore version marker before reloading articles. A matching ETag avoids downloading an unchanged response. See [the daily cost model](docs/costs.md). These settings reduce usage. They do not enforce a project-wide spending cap. Billing data can arrive late. To conserve student credits, deploy only for tests and presentations. Check Google's pricing for [Cloud Run](https://cloud.google.com/run/pricing), [Cloud Build](https://cloud.google.com/build/pricing) and [BigQuery](https://cloud.google.com/bigquery/pricing), and review [which services support spend caps](https://docs.cloud.google.com/billing/docs/how-to/budgets-spend-caps).

## Tests and documentation

```bash
make check
terraform -chdir=infra init
terraform -chdir=infra validate
terraform -chdir=infra test
```

`make check` runs the Python tests, builds the TypeScript frontend and runs Playwright in a local installation of Google Chrome. Use `make test` for Python tests alone. Terraform tests use mock providers. These checks do not deploy resources.

The [interactive API reference](http://127.0.0.1:8080/docs) is available while the local server is running. For an offline presentation, open [the six architecture diagrams](docs/diagramy.html) from your local checkout. Use the left and right arrow keys to switch views and **Zoom in** to inspect details.
