resource "google_artifact_registry_repository" "images" {
  project       = local.project
  location      = var.region
  repository_id = "radar"
  format        = "DOCKER"
  depends_on    = [google_project_service.api]

  cleanup_policies {
    id     = "remove-old-images"
    action = "DELETE"
    condition {
      older_than = "86400s"
    }
  }
  cleanup_policies {
    id     = "keep-newest"
    action = "KEEP"
    most_recent_versions {
      keep_count = 2
    }
  }
}

resource "google_artifact_registry_repository_iam_member" "push" {
  project    = local.project
  location   = var.region
  repository = google_artifact_registry_repository.images.repository_id
  role       = "roles/artifactregistry.writer"
  member     = google_service_account.app["build"].member
}

resource "google_storage_bucket" "staging" {
  project                     = local.project
  name                        = "${local.project}-build"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = true
  depends_on                  = [google_project_service.api]

  soft_delete_policy {
    retention_duration_seconds = 0
  }
  lifecycle_rule {
    action {
      type = "Delete"
    }
    condition {
      age = 1
    }
  }
}

resource "google_storage_bucket_iam_member" "read_source" {
  bucket = google_storage_bucket.staging.name
  role   = "roles/storage.objectViewer"
  member = google_service_account.app["build"].member
}
