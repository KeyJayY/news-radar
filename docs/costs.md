# News Radar cost estimate

Of the **$50 AGH credit**, leave **$10 unused** and use **$40** as the total working budget. Set aside **$1 for a one-hour cloud test**, including two builds and teardown. The model below suggests less than $0.10 for that session under normal conditions. Use `make down` afterwards. Closing the dashboard stops polling but leaves scheduled imports running.

These are planning estimates in USD for Belgium (`europe-west1`) at December 2026 prices, before educational credits. The [deployment test](testy.md) verified the application and cleanup. Only the billing report can confirm actual charges.

## Test usage on December 23, 2026

Both temporary projects were removed and their billing links were disabled. Budget **under $0.20 combined** for the two short sessions under the assumptions below. Until charges settle, count $0.20 against the working budget, leaving $39.80 available for planning. Google may report a different remaining balance when charges settle.

| Session | Cloud Build time | Import check | Planning allowance |
| --- | ---: | --- | ---: |
| Initial deployment and repeat build | 52 + 49 seconds | 113 unique articles on two checks | $0.10 |
| RSS diagnostics and cache validation | 54 seconds | 113 unique articles, 21,266 bytes for a compressed response, then HTTP 304 | $0.10 |

The three builds took 155 seconds in total. Rounding each up to a full minute gives $0.018 at the standard rate before the free allowance. The observed response size scales to about 0.28 MB at 1,500 articles, close to the 0.30 MB assumed below.

## Gemini analysis

Add model usage to the infrastructure estimates below. [Google’s global standard text prices](https://cloud.google.com/model-garden/pricing) for Gemini 3.1 Flash-Lite are $0.25 per million input tokens and $1.50 per million output tokens including reasoning. A planning example with 500 new articles per day, 250 input and 50 output tokens per article and 400 extra input tokens for each of 96 batches gives $0.07835 per day. Empty collections skip the model. Actual prompt size, reasoning and batch count vary.

A [five-article integration test](testy.md) on December 23, 2026 used 1,085 input and 319 output tokens. That batch cost an estimated $0.00074975. Repeating it 100 times would add about $0.075 per day for 500 articles. Together with the normal infrastructure scenarios below, that gives about $0.085–$0.135 per day before credits. This is a projection from a small sample. The 56-second deployment build is a separate one-time cost of approximately $0.006 before free allowances.

The worker reserves estimated cost in a Firestore transaction before each request. It allows one input token per UTF-8 byte of the request plus 512 tokens for framing, and reserves the full output limit. The worker settles from reported token counts. A missing usage report leaves the full reservation in place. The application falls back to local rules when a reservation would exceed **$0.15 per UTC day** or **$5 over the project lifetime**. The project counter survives deployments. Deleting the project deletes its ledger.

These controls cover this worker at the configured model rates. They cannot enforce a Cloud Billing cap. Keep the rates current. Check the structured `vertex_analysis` logs for estimated charges on completed batches and Billing for settled charges. Each new article adds one Firestore lookup for redelivery detection. Each successful model batch normally adds two budget reads and two writes, plus worker time while waiting for inference.

## One day with scheduled imports before model usage

Each scenario runs all 96 imports. A visible tab polls every 90 seconds. Assume one metadata read per poll and 1,500 document reads per snapshot reload. In the cached scenarios we model one reload and one full response every 15 minutes. Unchanged responses reuse the browser's copy. Restarts, published updates, manual refreshes and multiple tabs can change the totals.

| Usage | Polls | Full reloads | Firestore reads | Read cost | Data sent to Europe | Daily estimate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Imports only | 0 | 0 | 36,000 | $0 | $0 | ~$0.01 |
| One visible hour | 40 | 4 | 42,040 | $0 | <$0.001 | ~$0.01 |
| Visible for 24 hours | 960 | 96 | 180,960 | $0.043 | $0.003 | ~$0.06 |
| Every poll reloads all data for 24 hours | 960 | 960 | 1,476,960 | $0.471 | $0.032 | ~$0.52 |

The daily estimate includes a $0.01 planning allowance for writes, TTL, streaming, storage and other small charges with normal feed overlap. If every entry were new at every import, allow another $0.02 per day for the extra writes and deletions. The estimate assumes unused free quotas for compute, messaging, scheduling and queries. A month of continuous viewing at these rates would cost roughly $1.80 with caching or $15.60 with a full reload every time.

## Public access

The estimates above cover private use. The optional public reader adds one scale-to-zero Cloud Run service with one CPU, 512 MiB of memory and a maximum of one instance. It reuses news responses for 30 seconds and reports for five minutes per instance. Public traffic still consumes requests, compute time and outbound bandwidth. Anyone can load the page. A shared URL can generate more traffic than a single private tab. Instance limits do not enforce a fixed spending cap.

## How to check the estimate

- **[Firestore Standard](https://cloud.google.com/firestore/pricing)** uses regional prices. Select Belgium in the location picker. [Regional rates](https://techjacksolutions.com/mobile-tools/mobile-backends/firestore-pricing/) per 100,000 operations are $0.033 for reads, $0.099 for writes and $0.011 for deletes. The default database receives 50,000 free reads and 20,000 free writes daily. The collector checks up to 15 feeds × 25 candidate IDs × 96 runs = 36,000 documents. With all new articles, 1,440 batch metadata writes bring the daily total to 37,440 writes before retries. The 17,440 writes above the free quota would cost about $0.0173. Known articles are normally skipped. TTL deletes have no free quota. Expiring 36,000 documents costs about $0.0040.
- The **[network estimate](https://cloud.google.com/vpc/network-pricing)** uses $0.12/GiB for European internet delivery. A 0.30 MB compressed response repeated 960 times sends about 0.268 GiB. Without compression, 0.82 MB per response costs about $0.088 per day.
- Both private **[Cloud Run](https://cloud.google.com/run/pricing)** services scale to zero. At one vCPU and 512 MiB, 3,000 active instance-seconds per day cost about $0.076 before free usage. That example uses 90,000 vCPU-seconds in 30 days, below the monthly 180,000 allowance. Other projects can consume shared quotas.
- **[BigQuery](https://cloud.google.com/bigquery/pricing)** charges for streaming. At $0.01 per 200 MiB with a 1 KB minimum per streamed row, 36,000 small rows cost roughly $0.002. A report caps billed data at 20 MiB, about $0.00012 at $6.25/TiB beyond the free 1 TiB/month.
- Two one-minute **[Cloud Build](https://cloud.google.com/build/pricing)** default-pool builds on `e2-standard-2` cost $0.012 before the 2,500 free minutes per month. [Artifact Registry](https://cloud.google.com/artifact-registry/pricing) includes 0.5 GiB-month, [Pub/Sub](https://cloud.google.com/pubsub/pricing) includes 10 GiB of basic throughput per month and [Cloud Scheduler](https://cloud.google.com/scheduler/pricing) includes three jobs per billing account.

The $1 reserve is a planning choice. Terraform enforces no project-wide spending cap. Check **Billing → Credits** before each session and **Billing → Reports** afterwards, allowing for reporting delays.
