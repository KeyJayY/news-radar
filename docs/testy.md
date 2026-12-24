# News Radar test report

On December 23, 2026, we tested News Radar locally, deployed it to Google Cloud in `europe-west1`, published a second revision in the same project and removed the environment. The article counts below describe that session. Live feeds change over time.

## Test coverage

| Command | Result | Coverage |
| --- | --- | --- |
| `make test` | 111/111 passed | Feed parsing, classification, model response validation, budget reservations, SQLite, legacy links, HTTP endpoints, feed failures, structured events, snapshot revalidation, Pub/Sub messages and mocked Firestore and BigQuery clients |
| `make e2e` | 24/24 passed | Desktop and mobile Chrome layouts, publisher filters, full topic ranking, heading and label alignment, chart interactions, partial feed failures, topic ranking, source reports, article details, filters, bookmarks and keyword tracking |
| `terraform -chdir=infra validate` | Passed | Configuration syntax and installed provider schemas |
| `terraform -chdir=infra test` | 5/5 passed | Project setup, private deployment, optional public reader, worker-only model configuration, log-based counters and dashboard filters using mock providers |
| `make cloud-test` | Passed | Anonymous access denial, authenticated requests, scheduled import and comparison of both data stores |

The local Linux AMD64 container ran with one CPU and 512 MiB of memory. It fetched 163 articles from eight feeds. The SQLite row count matched the sum of the source report counts. The separate demo dataset contained 720 articles.

### Layout regression checks

The alignment tests cover 13 viewport widths from 320 to 1,440 CSS pixels, including 992 pixels and both sides of the two-column breakpoint. They compare the vertical centers of the headings in each row, publisher marks and names, and sentiment dots and labels. The tolerance is half a CSS pixel. They also check for horizontal overflow and verify that the overview and article dialog each use a single divider.

## First Google Cloud deployment

1. Terraform tracked 42 resources, including the random project suffix, API activations and IAM grants. The first Artifact Registry creation attempt returned a permission error. A retry succeeded with the same permissions. The deployment script now retries this specific error once.
2. Cloud Build completed the first build in 52 seconds and the second in 49 seconds. The second deployment updated both Cloud Run services in the existing project.
3. Anonymous requests for the dashboard and article list returned HTTP 403. The authenticated operator received HTTP 200. We checked the live dashboard, article details and BigQuery report in Chrome through the local proxy.
4. Cloud Scheduler invoked the collector. Pub/Sub delivered five batches during the first import. The worker acknowledged each with HTTP 200. Firestore already held 88 documents while the first BigQuery report was still empty. The test waited for the two results to agree.
5. The first import yielded 113 unique articles in Firestore and 113 in BigQuery. A second scheduled import produced the same counts. Six of eight feeds responded successfully from Cloud Run. Bankier and TVN24 returned HTTP errors. The dashboard identified both unavailable feeds and displayed results from the other six.

| Publisher | Articles in the report |
| --- | ---: |
| Interia | 25 |
| Polsat News | 25 |
| RMF24 | 25 |
| Spider's Web | 25 |
| Nauka w Polsce | 9 |
| Niebezpiecznik | 4 |
| **Total** | **113** |

## Second deployment and RSS diagnosis

We deployed the collector with status reporting, retry handling and snapshot caching to a fresh project in the same region. Cloud Build took 54 seconds. The collector completed in 1.96 seconds. All five Pub/Sub deliveries received HTTP 200. Firestore and BigQuery again agreed on 113 articles and the same publisher counts as above.

The two missing publishers, TVN24 and Bankier, each returned **HTTP 403** from Cloud Run. Both feeds returned HTTP 200 on the local network. The status shows that the remote servers refused these requests. It does not identify their access rules. The reader reports the failure and continues with the other feeds. The local dashboard remains available for a demonstration with all eight publishers when their feeds are reachable.

The live JSON response used 21,266 bytes with gzip, down from 59,768 bytes. A second request with a matching ETag returned HTTP 304. We tested the final typography, publisher marks, sentiment ring and filter interactions locally after the cloud image had been built.

## Teardown

After the test, `make down` returned `Destroy complete! Resources: 42 destroyed.` The command `terraform -chdir=infra state list` returned an empty list. Google Cloud reported project state `DELETE_REQUESTED` and `billingEnabled=false`. During the first deployment, removing the Firestore TTL policy alone took 5 minutes and 53 seconds.

For the second teardown, Terraform left the field policy in place until it deleted the entire database. The database took two seconds to delete. All 42 resources left the state. Google again reported `DELETE_REQUESTED` with billing disabled.

## Rebuild the offline diagrams

The [offline viewer](diagramy.html) uses the six Mermaid blocks in the [architecture guide](architektura.md). After editing a diagram, run the commands below from the repository root. The generator needs the frontend dependencies and a local installation of Chrome.

```bash
npm install --prefix .local mermaid@11
node scripts/diagrams.cjs
```

## Public reader verification

An anonymous Chrome session opened the Cloud Run URL directly and loaded the live dashboard, source report and article details. The first successful public snapshot contained 113 articles from six publishers. The private API returned HTTP 403 to anonymous users. The public service rejected POST requests to both import and push paths with HTTP 405. A conditional request returned HTTP 304. The first requests briefly returned HTTP 502 while the new service identity received access to the private API.

## Monitoring verification

On December 23, 2026, Terraform enabled Cloud Monitoring and created three user-defined log-based counters and the **News Radar | Feed processing** dashboard in the public deployment. The follow-up plan reported no changes. The scheduler check found 120 distinct articles in both Firestore and BigQuery. The public reader returned the same 120 articles.

| Event during the test import | Application logs | Cloud Monitoring |
| --- | ---: | ---: |
| Articles published to Pub/Sub | 1 | 1 |
| Articles saved by the worker | 1 | 1 |
| Feeds that failed | 2 | 2 |

The collector and worker recorded the same hashed article ID for Polsat News. The two failure series identified TVN24 and Bankier. The local collector parsed 25 entries from each of these feeds. Cloud Run received HTTP 403 for both without following a redirect. The TVN24 response carried a CloudFront identifier. [CloudFront can relay a 403 from multiple sources](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/http-403-permission-denied.html), so the exact rule remains unknown. The Bankier response included [Cloudflare's challenge header](https://developers.cloudflare.com/cloudflare-challenges/challenge-types/challenge-pages/detect-response/).

To repeat the check, run `make cloud-test`, then use the [log filter and dashboard](../README.md#application-monitoring). Allow time for metrics to appear. Counts vary with feed availability and newly published articles. The two article counters can remain flat during a successful run if every URL is already known.


## Expanded feed coverage

A temporary local SQLite database received 308 articles from all 15 feeds during a single run. All 18 topics were present. In the first cloud import after adding WP and Onet, the public reader returned 15 WP articles and 20 Onet articles.

The browser tests check all seven new publisher marks and filters on desktop and mobile. The topic dialog lists all 18 topics in the test database. Tests verify keyboard dismissal, focus restoration and navigation to a topic outside the top five. A backend regression test checks that older articles reflect updated classification rules without changing stored records.

After adding TVP Info, Money.pl, Business Insider, Defence24 and Antyweb, the scheduler check counted 266 articles in Firestore and 266 distinct IDs in BigQuery across 13 publishers. The public Cloud Run dashboard returned HTTP 200. Its live API included all seven new publishers and all 18 topics. TVN24 and Bankier still returned HTTP 403. These results describe one import on December 23, 2026.


## Overlapping topics

The classifier tests cover Polish word boundaries, repeated mentions, ranking ties, the three-topic limit and the single fallback label. A snapshot test checks that an older record gains secondary labels without a database write.

On desktop and mobile, a three-article fixture includes one story about both foreign affairs and politics, one political story and one legacy sports record. The ranking counts four topic memberships. Both the stacked chart and the sentiment ring count three articles. The two-topic filter returns just the shared story. Searching for the secondary label finds it too.

On December 23, 2026, the scheduled import at 21:30 UTC queued five new articles. The public API returned 271 distinct live articles. Of these, 198 had one topic, 65 had two and 8 had three. Thirteen appeared under both *Polityka* and *Świat*. All 271 topic lists matched a local classification of the same headline and summary. The demo API returned 720 distinct records with the primary topic first.

## Vertex AI and publisher access

On December 23, 2026, the first scheduled check after rollout found 274 distinct articles in each store. No new URLs appeared, so it made no inference request. Cloud Run received HTTP 403 for TVN24 and Bankier, including Bankier’s finance, stock market, business and currency feeds. The primary Bankier response indicated a Cloudflare challenge.

For a one-time integration test we fetched five real articles from Bankier’s finance feed locally and published them to the normal Pub/Sub topic. At 21:47 UTC the deployed worker accepted five of five Gemini results. The model reported 1,085 input tokens and 319 output tokens. The Firestore budget document recorded $0.00074975 in estimated spend with no open reservations. The public API returned 274 rule-based and five model-classified articles. The 720 demo records still used local rules.

Chrome displayed the article about a fraudulent PKP Intercity rewards offer under both *Cyberbezpieczeństwo* and *Transport*, with a negative tone and a Polish explanation. A second cloud check returned 279 distinct articles in each store and HTTP 304 on revalidation. The weekly report included 14 publishers because of the one-time sample. Automated collection still reached 13 of 15 publishers. The post-deployment Terraform plan showed no outstanding changes.

## Live dashboard only

On December 24, 2026, the app stopped serving synthetic data. The earlier test results above refer to previous releases. Playwright now seeds 720 records in a temporary SQLite database outside the application image. The browser tests cover bookmarked URLs with `?demo=true`, saved articles from older versions, read-only refresh and an empty public feed. The API tests check that legacy query parameters return the same feed and source report as the default routes.

On the public Cloud Run service, both the original and legacy news URLs returned the same 514 records with publisher links. The BigQuery report counted 514 articles. Chrome showed 471 articles for the last 24 hours at widths of 375 and 1,440 pixels. The screenshot in the README was taken immediately after deployment. The source indicator reflects errors seen by the current API instance and can show all sources before its first collection.
