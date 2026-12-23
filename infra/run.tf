resource "google_cloud_run_v2_service" "app" {
  for_each             = local.deploy ? toset(["api", "worker"]) : toset([])
  project              = local.project
  location             = var.region
  name                 = "news-${each.key}"
  deletion_protection  = false
  invoker_iam_disabled = false
  depends_on = [
    google_artifact_registry_repository.images,
    google_firestore_database.db,
    google_bigquery_table.events,
    google_project_iam_member.project_roles,
    google_project_iam_member.classify,
    google_bigquery_dataset_iam_member.events,
    google_pubsub_topic_iam_member.publish
  ]

  scaling {
    min_instance_count = 0
    max_instance_count = 1
  }
  template {
    service_account                  = google_service_account.app[each.key].email
    timeout                          = "100s"
    max_instance_request_concurrency = 8

    containers {
      image = var.image
      resources {
        cpu_idle = true
        limits   = { cpu = "1", memory = "512Mi" }
      }
      dynamic "env" {
        for_each = each.key == "worker" ? [1] : []
        content {
          name  = "USE_VERTEX"
          value = "1"
        }
      }
      env {
        name  = "ROLE"
        value = each.key
      }
      env {
        name  = "REGION"
        value = var.region
      }
      env {
        name  = "RADAR_PROJECT"
        value = local.project
      }
    }
  }
}

# Google-managed service agents mint OIDC tokens on behalf of these invokers.
# GCP grants serviceAgent roles automatically in newly created projects.
resource "google_cloud_run_v2_service_iam_member" "invoke" {
  for_each = local.deploy ? {
    schedule = "api"
    user     = "api"
    push     = "worker"
  } : {}
  project  = local.project
  location = var.region
  name     = google_cloud_run_v2_service.app[each.value].name
  role     = "roles/run.invoker"
  member   = each.key == "user" ? "user:${var.user_email}" : google_service_account.app[each.key].member
}
