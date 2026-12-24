# Five-minute News Radar walkthrough

## Before class

1. Run `make up` early. Project creation, API activation, image builds and IAM propagation take several minutes.
2. Run `make cloud-test` at least once before presenting. The [first scheduled job in a region](https://docs.cloud.google.com/scheduler/docs/schedule-run-cron-job) may take up to five minutes to start. Leave at least one minute between imports.
3. If the optional public dashboard is enabled, share the URL from `make status` under `public_url`. For operator controls, run `make proxy`. Open the [live dashboard](http://127.0.0.1:8081/).
4. Use `make status` to find the project ID and open `monitoring_url`. Select the last six hours. Open the [application log filter](../README.md#application-monitoring) in Logs Explorer and the [offline diagram viewer](diagramy.html) at **C2 · Containers**.

## Walkthrough

| Time | Show | Explain |
| --- | --- | --- |
| 0:00–0:40 | Select seven days and switch the topic ranking to change. | Start with a rise in coverage, then select the topic to see the articles behind it. Point out the last update time and number of responding sources. |
| 0:40–1:25 | Choose two topics that appear on the same story, such as *Polityka* and *Świat*. Open a story, save it and follow a keyword from the headline. | The ranking counts the story under both topics. The publication chart and sentiment ring count it once. Shared words help match headlines. |
| 1:25–2:10 | Show the container diagram and the RSS import sequence. | Cloud Scheduler calls the API every 15 minutes. The collector publishes batches to Pub/Sub. The worker reserves model budget in Firestore. Open a new live article to show the Gemini tone explanation. If it used local rules, explain the fallback. BigQuery stores only report fields. |
| 2:10–3:20 | Show an `import_complete` log, the three Cloud Monitoring charts and the [Terraform metric filters](../infra/monitoring.tf). | Follow an article ID from publication to analysis. A failed feed increments its own counter while other feeds continue. If a scheduled import finds no new articles, the summary shows zero queued. |
| 3:20–4:20 | Load the source report, follow a link to the original article and inspect a chart interval. | Firestore supplies recent articles. BigQuery aggregates a full week of data. The report and dashboard can cover different time windows. |
| 4:20–5:00 | Show the [Cloud Run configuration](../infra/run.tf), stop the proxy and start `make down`. | All services scale to zero between requests. The scheduler still triggers the API, so the final step removes the project. Allow extra time for cleanup. |

**Before leaving**, run `terraform -chdir=infra state list`. It should return an empty list. Google Cloud may still show the project as pending deletion.

## Questions to prepare for

**What if one publisher goes offline?** The collector continues with the remaining feeds and shows the source name and either the HTTP status or a failure category. Timeouts and selected temporary server failures trigger one retry. If every feed fails, the API returns HTTP 503 and preserves previously collected data.

**What if Pub/Sub delivers a message twice?** Firestore writes to the same document ID. BigQuery can store a second row, so the report counts distinct article IDs.

**What if BigQuery fails after Firestore succeeds?** The worker returns an error and Pub/Sub retries the batch. If the message expires before delivery succeeds, the stores may disagree. A production deployment could add a dead-letter topic and a reconciliation job.

**Who can access the dashboard?** The optional public reader serves news and reports to anyone with the URL. Cloud Run checks invocation permissions for the API and worker. The operator connects through a local authenticated proxy. Cloud Scheduler and Pub/Sub use separate service accounts.

**What if there is no internet connection?** Run `make setup`, `make build` and `make import` before class. Start `.venv313/bin/python -m uvicorn api.main:app --port 8080` and open the [local dashboard](http://127.0.0.1:8080/). It reads previously imported articles from SQLite for up to seven days after publication. The [recorded cloud test results](testy.md) and [diagrams](diagramy.html) also work offline.
