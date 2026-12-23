resource "google_pubsub_topic" "news" {
  project    = local.project
  name       = "news"
  depends_on = [google_project_service.api]
}

resource "google_pubsub_topic_iam_member" "publish" {
  project = local.project
  topic   = google_pubsub_topic.news.name
  role    = "roles/pubsub.publisher"
  member  = google_service_account.app["api"].member
}

resource "google_pubsub_subscription" "worker" {
  count                      = local.deploy ? 1 : 0
  project                    = local.project
  name                       = "news-worker"
  topic                      = google_pubsub_topic.news.id
  ack_deadline_seconds       = 120
  message_retention_duration = "3600s"
  depends_on                 = [google_cloud_run_v2_service_iam_member.invoke]

  retry_policy {
    minimum_backoff = "20s"
    maximum_backoff = "300s"
  }

  push_config {
    push_endpoint = "${google_cloud_run_v2_service.app["worker"].uri}/api/push"
    oidc_token {
      service_account_email = google_service_account.app["push"].email
      audience              = google_cloud_run_v2_service.app["worker"].uri
    }
  }
}

resource "google_cloud_scheduler_job" "collect" {
  count            = local.deploy ? 1 : 0
  project          = local.project
  name             = "collect-news"
  schedule         = "*/15 * * * *"
  time_zone        = "Etc/UTC"
  region           = var.region
  attempt_deadline = "120s"
  depends_on       = [google_pubsub_subscription.worker]

  http_target {
    http_method = "POST"
    uri         = "${google_cloud_run_v2_service.app["api"].uri}/api/collect"
    oidc_token {
      service_account_email = google_service_account.app["schedule"].email
      audience              = google_cloud_run_v2_service.app["api"].uri
    }
  }
}
