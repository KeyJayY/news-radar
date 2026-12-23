# News Radar architecture

News Radar collects articles from Polish RSS and Atom feeds. Readers can track how coverage changes over time and compare how publishers describe the same event. After an interest rate announcement, for example, a reader can search for loans and compare headlines across outlets.

| Question | View |
| --- | --- |
| Who uses News Radar and who supplies the articles? | [C1 · System context](#c1) |
| Which applications and data stores communicate over the network? | [C2 · Containers](#c2) |
| How do the API and worker divide the work? | [C3 · Components](#c3) |
| How does the code read and write data? | [C4 · Code](#c4) |
| When does an imported article appear on the dashboard? | [RSS import sequence](#import) |
| How does the system run on Google Cloud? | [GCP deployment](#deployment) |

Open the [offline viewer](diagramy.html) to present all six views without an internet connection.

<a id="c1"></a>
## C1 · System context

```mermaid
flowchart LR
    reader(["Reader<br/>Person"]) -->|"Searches for and follows topics"| radar["News Radar<br/>News analysis system"]
    radar -->|"Fetches headlines, summaries and links"| media["News publishers<br/>External systems"]
    reader -->|"Opens the original article"| media
    operator(["Project operator<br/>Person"]) -->|"Starts and shuts down the demo"| radar
    radar -->|"Classifies public RSS text"| model["Gemini on Vertex AI"]
    classDef person fill:#183b59,color:#fff,stroke:#183b59
    classDef service fill:#116e61,color:#fff,stroke:#116e61
    classDef external fill:#465468,color:#fff,stroke:#465468
    class reader,operator person
    class radar service
    class media,model external
```

During a classroom demo, one person can act as both the reader and the operator. Demo mode displays fictional articles without links to external publishers.

<a id="c2"></a>
## C2 · Containers

In the C4 model, a container represents an application or a data store. The React client runs in the browser. The optional public reader serves the React files and forwards two specific GET requests to the private API with a Google ID token. The operator can also use the private UI to trigger imports.

```mermaid
flowchart TB
    user(["Reader"])
    feeds["News publishers"]
    subgraph system["News Radar"]
        ui["Web application<br/>React and TypeScript<br/>Filters, charts and news feed"]
        prefs[("localStorage<br/>Watchlist and bookmarks")]
        timer["Cloud Scheduler<br/>Import schedule"]
        api["API and feed collector<br/>FastAPI on Cloud Run<br/>Serves the UI and fetches articles"]
        queue["Pub/Sub · news<br/>Topic with a push subscription"]
        worker["Analysis worker<br/>FastAPI on Cloud Run<br/>Classifies topics and sentiment"]
        db[("Firestore · articles<br/>Articles and analysis results")]
        bq[("BigQuery · radar.events<br/>Source report data")]
        ui <-->|"Reads and saves preferences"| prefs
        publicUI["Optional public reader<br/>FastAPI on Cloud Run"]
        ui -->|"Public HTTPS"| publicUI
        publicUI -->|"News and reports · OIDC"| api
        ui -->|"Authenticated operator"| api
        timer -->|"Every 15 min · HTTPS with OIDC"| api
        api -->|"Publishes up to 25 articles per batch"| queue
        queue -->|"HTTPS push with OIDC"| worker
        worker -->|"Reserves budget and saves results"| db
        worker -->|"New titles and summaries"| vertex["Vertex AI · Gemini"]
        worker -->|"Appends rows"| bq
        api -->|"Reads articles"| db
        api -->|"On-demand report · SQL"| bq
    end
    user -->|"Uses the dashboard"| ui
    api -->|"HTTPS · RSS or Atom"| feeds
```

### Why the dashboard and report can differ

- **Dashboard.** The charts use up to 1,500 of the most recent articles published in the past seven days. Changing the time window recalculates the charts. Search and filters apply to the article list.
- **Source report.** BigQuery counts distinct article IDs for each publisher over a full week. It receives only the ID, publisher and publication timestamp. Each query limits billable bytes to 20 MiB.
- **Example.** If the system collects 2,000 unique articles in a week, the report can count all 2,000 while the charts include at most 1,500. Filters and the delay between writes to the two stores can also affect the counts.

<a id="c3"></a>
## C3 · Backend components

```mermaid
flowchart TB
    web["React application"]
    scheduler["Cloud Scheduler"]
    feeds["RSS and Atom feeds"]
    subgraph api["Cloud Run · API"]
        read["Query handlers<br/>GET /api/news and GET /api/report"]
        demo["Demo data generator<br/>Synthetic articles"]
        collector["Feed collector<br/>POST /api/collect"]
        parser["Feed parser<br/>httpx and feedparser"]
        adapter["API data adapter<br/>Reads data and publishes batches"]
        read -->|"Demo mode"| demo
        read -->|"Live data"| adapter
        collector -->|"Requests feeds"| parser
        collector -->|"Passes new articles"| adapter
    end
    topic["Pub/Sub · news"]
    subgraph worker["Cloud Run · Analysis worker"]
        push["Push handler<br/>POST /api/push"]
        sink["Storage adapter<br/>CloudStore.persist"]
        analyzer["Article analyzer<br/>Polish language rules"]
        classifier["Model client<br/>Budget and response validation"]
        sink -->|"New records"| classifier
        push -->|"Passes the decoded batch"| sink
        sink -->|"Calls analyze for each article"| analyzer
    end
    db[("Firestore")]
    bq[("BigQuery")]
    publicUI["Public reader · optional<br/>30 s news and 5 min report caches"]
    web -->|"Public access"| publicUI
    publicUI -->|"Fixed GET routes · OIDC"| read
    web -->|"Private access"| read
    web -->|"Operator only"| collector
    scheduler --> collector
    parser -->|"HTTPS GET"| feeds
    adapter -->|"Publishes"| topic
    topic --> push
    adapter -->|"Reads"| db
    adapter -->|"Aggregates"| bq
    classifier -->|"Budget transaction"| db
    classifier -->|"One request per eligible batch"| model["Vertex AI · Gemini"]
    sink -->|"Writes documents"| db
    sink -->|"Writes events"| bq
```

The [request handlers](../api/main.py) coordinate imports and queries. The [feed parser and analyzer](../api/analysis.py) strip HTML from titles and summaries, remove tracking parameters from URLs and assign up to three topics. In the local rules, each distinct matching headline fragment contributes three points. A new match found only in the summary contributes one. The highest score determines the primary topic, with ties resolved in rule order. Up to two further topics qualify with at least two points each. With no matches the only topic is *Kraj*.

The API preserves `topic` for older clients and returns `topics` in order of relevance with the primary topic first. The ranking includes every assigned topic. The stacked publication chart groups exclusively by the primary topic. Both topic filters must match the same article when the reader selects two topics. Older bookmarks can still use the single `topic` field.

The [Vertex AI client](../api/vertex.py) sends the global Gemini endpoint a numbered list of RSS headlines and summaries. It validates the returned indices, topic names, tone and explanation. The worker stores valid results with the model identifier. On reads the API preserves these labels and refreshes rule-based records locally. Demo data stays offline.

The collector fetches feeds concurrently and reports each unavailable source by name and HTTP status or error category. The collector retries a timeout once. It also retries HTTP 502, 503 or 504 once if the response carries no `Retry-After` header. The collector never repeats the same URL on HTTP 403. For Bankier it can try the publisher’s [section feeds](https://www.bankier.pl/rss) in order, stopping at the first successful section. Failed sections have a 24-hour cooldown within each collector process. If all feeds fail, the API returns HTTP 503. A process lock prevents overlapping imports on the same instance. Each attempt starts a one-minute cooldown.

Tone ranges from −1 (negative) through 0 (neutral, uncertain or mixed) to 1 (positive). Gemini considers the consequences described in the text. If a batch exceeds the [budget](costs.md), the model fails or a verdict is invalid, the worker uses language rules. These handle common negations and economic phrases before comparing positive and negative word counts. For example, *Nie doszło do awarii* (“There was no outage”) is neutral and *Spadek bezrobocia* (“Falling unemployment”) is positive. Both methods can miss irony or context.

<a id="c4"></a>
## C4 · Storage code

The diagram shows the public operations in [api/store.py](../api/store.py) and their dependencies. The `open_store()` factory selects `CloudStore` when `RADAR_PROJECT` is set and `LocalStore` otherwise. Both adapters support submitting articles, reading recent headlines and generating reports. Only the cloud worker calls `persist()`.

```mermaid
classDiagram
    class StoreModule {
        <<module>>
        open_store()
    }
    class LocalStore {
        +connect()
        +recent() list
        +submit(items) int
        +report() dict
    }
    class CloudStore {
        +known_urls(urls) set
        +recent() list
        +submit(items) int
        +persist(items)
        +report() dict
        +post(url, data) dict
    }
    class AnalysisModule {
        <<module>>
        analyze(item) dict
    }
    class VertexModule {
        <<module>>
        enrich(store, rows)
        apply_verdicts(rows, response) int
    }
    class SQLite {
        <<storage>>
    }
    class Firestore {
        <<storage>>
    }
    class PubSub {
        <<messaging>>
    }
    class BigQuery {
        <<storage>>
    }
    StoreModule ..> LocalStore : creates locally
    StoreModule ..> CloudStore : creates on GCP
    LocalStore ..> AnalysisModule : submit
    LocalStore --> SQLite : article
    CloudStore ..> AnalysisModule : persist
    CloudStore ..> VertexModule : enrich new records
    VertexModule --> Firestore : reserve and settle
    CloudStore --> PubSub : submit
    CloudStore --> Firestore : lookups, reads and writes
    CloudStore --> BigQuery : report and persist
```

| Operation | Local environment | Google Cloud |
| --- | --- | --- |
| `submit(items)` | Analyzes entries and returns the number of new SQLite rows. | Publishes batches and returns the number of entries sent. |
| `persist(items)` | The local adapter handles analysis and storage inside `submit`. | The Pub/Sub handler passes the batch to the worker for analysis and storage. |
| `known_urls(urls)` | SQLite rejects duplicate IDs on insert. | Checks timestamps for the current feed candidates by document ID. |
| `recent()` | Reads the `article` table. | Checks the version in `metadata/news`. Reloads articles when the version changes, on a cold start or after 15 minutes. |
| `report()` | Counts articles by publisher in SQLite. | Runs a query using `COUNT(DISTINCT article_id)`. |

<a id="import"></a>
## RSS import sequence

```mermaid
sequenceDiagram
    autonumber
    participant S as Cloud Scheduler
    participant A as API
    participant R as Publishers
    participant P as Pub/Sub
    participant W as Analysis worker
    participant F as Firestore
    participant G as Gemini
    participant B as BigQuery
    participant U as Dashboard
    S->>A: POST /api/collect
    A->>R: Fetch feeds
    R-->>A: RSS or Atom
    A->>F: Look up candidate article IDs
    F-->>A: Timestamps of known articles
    opt New articles found
        A->>P: Publish article batches
        P-->>A: Acknowledge publication
    end
    A-->>S: Import result
    loop For each published batch
        P->>W: POST /api/push
        W->>W: Generate IDs and rule-based labels
        W->>F: Check for redelivery and reserve model budget
        opt New articles within budget
            W->>G: Send numbered titles and summaries
            G-->>W: Verdicts and token counts
            W->>F: Settle token usage
            W->>W: Apply validated verdicts
        end
        W->>F: Commit articles and snapshot version
        W->>B: Append rows for the source report
        alt Both writes succeed
            W-->>P: HTTP 2xx
        else A write fails
            W-->>P: Error response
            P->>W: Redeliver batch
        end
    end
    U->>A: GET /api/news
    A->>F: Check snapshot version
    opt New or stale snapshot
        A->>F: Fetch latest articles
        F-->>A: Article documents
    end
    A-->>U: JSON or HTTP 304 for a matching ETag
```

**When does an article become visible?** Pub/Sub acknowledges a batch once it accepts the messages. The article appears after the worker writes it to Firestore and the dashboard refreshes. Those steps can finish before or after the collector responds to the scheduler.

**What happens on redelivery?** The worker derives the Firestore document ID from the normalized URL. A retry skips model calls and article writes for IDs already saved within the past week. BigQuery can store multiple rows for a single article, so the report counts distinct IDs. Different URLs covering the same event remain separate articles.

<a id="wdrozenie"></a>
<a id="deployment"></a>
## GCP deployment

```mermaid
flowchart TB
    visitor["Public browser"]
    subgraph computer["Operator workstation"]
        browser["Browser"]
        proxy["Local gcloud proxy"]
        tf["Terraform and Make"]
        browser -->|"HTTP over localhost"| proxy
    end
    subgraph project["Temporary Google Cloud project"]
        subgraph build["Image build"]
            staging[("Cloud Storage<br/>Source archive")]
            builder["Cloud Build"]
            registry[("Artifact Registry<br/>Application image")]
            builder -->|"Fetches source"| staging
            builder -->|"Pushes image"| registry
        end
        subgraph runtime["Application runtime"]
            publicUI["Cloud Run · Reader<br/>Optional public access"]
            publicUI -->|"OIDC · GET only"| api
            api["Cloud Run · API<br/>Private access"]
            worker["Cloud Run · Analysis worker<br/>Private access"]
            scheduler["Cloud Scheduler"]
            queue["Pub/Sub"]
            firestore[("Firestore")]
            bigquery[("BigQuery")]
            scheduler -->|"OIDC"| api
            api -->|"Publishes"| queue
            queue -->|"OIDC"| worker
            api -->|"Reads"| firestore
            api -->|"Reads"| bigquery
            worker -->|"Predict"| vertex["Vertex AI · Gemini"]
            worker -->|"Budget and articles"| firestore
            worker -->|"Writes"| bigquery
        end
        registry -.->|"Shared image"| publicUI
        registry -.->|"Shared image"| api
        registry -.->|"Shared image"| worker
    end
    visitor -->|"HTTPS"| publicUI
    tf -->|"Uploads source"| staging
    tf -->|"Starts build"| builder
    tf -.->|"Creates and destroys resources"| runtime
    proxy -->|"HTTPS with operator credentials"| api
```

- **Local development.** `make dev` starts the application with SQLite. The [demo generator](../api/demo.py) creates synthetic data in memory and keeps it separate from imported news.
- **Cloud access.** Each Cloud Run service can scale to zero. Cloud Scheduler still invokes the API every 15 minutes. Access through `make proxy` requires permission to invoke the API service.
- **Retention.** Firestore article documents expire seven days after publication. BigQuery partitions expire after eight days. Queries filter by publication time so results cover only the past week, even while TTL deletion is pending.
- **Cleanup.** `make down` deletes the cloud environment and its data. Keep the local Terraform state until deletion finishes. The browser retains local preferences for each application origin.

See the [Terraform configuration](../infra/) and the offline tests for [analysis](../tests/test_analysis.py), [storage adapters](../tests/test_store.py) and [demo data](../tests/test_demo.py).
