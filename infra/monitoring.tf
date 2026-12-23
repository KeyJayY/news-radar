locals {
  counters = {
    articles_imported = { role = "api", title = "Articles published to Pub/Sub" }
    articles_analyzed = { role = "worker", title = "Articles saved to Firestore and BigQuery" }
    rss_fetch_errors  = { role = "api", title = "Feed failures after retries" }
  }
}

# One matching structured application log entry equals one event.
resource "google_logging_metric" "news" {
  for_each    = local.counters
  project     = local.project
  name        = each.key
  description = each.value.title
  filter      = <<-FILTER
    resource.type="cloud_run_revision"
    resource.labels.service_name="news-${each.value.role}"
    jsonPayload.event="${each.key}"
    jsonPayload.source:*
  FILTER
  metric_descriptor {
    metric_kind = "DELTA"
    value_type  = "INT64"
    unit        = "1"
    labels {
      key         = "publisher"
      value_type  = "STRING"
      description = "Configured RSS or Atom source"
    }
  }
  label_extractors = { publisher = "EXTRACT(jsonPayload.source)" }
  depends_on       = [google_project_service.api]
}

resource "google_monitoring_dashboard" "pipeline" {
  project = local.project
  dashboard_json = jsonencode({
    displayName = "News Radar | Feed processing"
    gridLayout = {
      columns = "1"
      widgets = [for key in ["articles_imported", "articles_analyzed", "rss_fetch_errors"] : {
        title = local.counters[key].title
        xyChart = {
          dataSets = [{
            plotType           = "STACKED_BAR"
            minAlignmentPeriod = "900s"
            timeSeriesQuery = {
              timeSeriesFilter = {
                filter = "metric.type=\"logging.googleapis.com/user/${google_logging_metric.news[key].name}\" AND resource.type=\"cloud_run_revision\""
                aggregation = {
                  alignmentPeriod    = "900s"
                  perSeriesAligner   = "ALIGN_SUM"
                  crossSeriesReducer = "REDUCE_SUM"
                  groupByFields      = ["metric.label.publisher"]
                }
              }
            }
          }]
          yAxis = { label = "Events", scale = "LINEAR" }
        }
      }]
    }
  })
}

output "monitoring_url" {
  value = "https://console.cloud.google.com/monitoring/dashboards/builder/${basename(google_monitoring_dashboard.pipeline.id)}?project=${local.project}"
}
