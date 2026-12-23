variable "public_dashboard" {
  description = "Deploy a read-only public dashboard. The API and worker keep IAM authentication."
  type        = bool
  default     = false
  nullable    = false
}

locals {
  publish = var.public_dashboard && local.deploy
}

resource "google_service_account" "reader" {
  count        = local.publish ? 1 : 0
  project      = local.project
  account_id   = "news-reader"
  display_name = "News Radar public dashboard"
  depends_on   = [google_project_service.api]
}

resource "google_cloud_run_v2_service_iam_member" "reader" {
  count    = local.publish ? 1 : 0
  project  = local.project
  location = var.region
  name     = google_cloud_run_v2_service.app["api"].name
  role     = "roles/run.invoker"
  member   = google_service_account.reader[0].member
}

resource "google_cloud_run_v2_service" "reader" {
  count                = local.publish ? 1 : 0
  project              = local.project
  location             = var.region
  name                 = "news-reader"
  deletion_protection  = false
  invoker_iam_disabled = true
  depends_on           = [google_cloud_run_v2_service_iam_member.reader]

  scaling {
    min_instance_count = 0
    max_instance_count = 1
  }
  template {
    service_account                  = google_service_account.reader[0].email
    timeout                          = "45s"
    max_instance_request_concurrency = 8
    containers {
      image = var.image
      resources {
        cpu_idle = true
        limits   = { cpu = "1", memory = "512Mi" }
      }
      env {
        name  = "ROLE"
        value = "reader"
      }
      env {
        name  = "API_ORIGIN"
        value = google_cloud_run_v2_service.app["api"].uri
      }
    }
  }
}

output "public_url" {
  value = local.publish ? google_cloud_run_v2_service.reader[0].uri : ""
}
