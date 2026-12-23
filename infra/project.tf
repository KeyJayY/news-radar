variable "billing_account" {
  description = "Cloud Billing account ID, supplied externally for this deployment."
  type        = string
  nullable    = false
  validation {
    condition     = can(regex("^[A-Z0-9]{6}-[A-Z0-9]{6}-[A-Z0-9]{6}$", var.billing_account))
    error_message = "Use the billing account ID in XXXXXX-XXXXXX-XXXXXX format."
  }
}

variable "org_id" {
  description = "Optional numeric organization ID for the new project."
  type        = string
  default     = ""
  validation {
    condition     = can(regex("^[0-9]*$", var.org_id))
    error_message = "Supply a numeric organization ID or an empty string."
  }
}

variable "user_email" {
  description = "Google user allowed to invoke the API."
  type        = string
  nullable    = false
  validation {
    condition     = can(regex("^[^ @:]+@[^ @:]+$", var.user_email))
    error_message = "Supply a Google account email address."
  }
}

variable "image" {
  description = "Container URL with tag or digest. Empty during the initial infrastructure bootstrap."
  type        = string
  default     = ""
  nullable    = false
}

variable "region" {
  type    = string
  default = "europe-west1"
}

# A deleted project ID cannot be reused. No existing project can be selected.
resource "random_id" "suffix" {
  byte_length = 6
}

resource "google_project" "radar" {
  name            = "News Radar"
  project_id      = "news-radar-${random_id.suffix.hex}"
  org_id          = var.org_id == "" ? null : var.org_id
  billing_account = var.billing_account
  deletion_policy = "DELETE"
}

locals {
  project = google_project.radar.project_id
  deploy  = var.image != ""
}

resource "google_project_service" "api" {
  for_each = toset([
    "aiplatform", "artifactregistry", "bigquery", "cloudbuild", "cloudresourcemanager",
    "cloudscheduler", "firestore", "iam", "iamcredentials", "logging",
    "monitoring", "pubsub", "run", "storage"
  ])
  project = local.project
  service = "${each.key}.googleapis.com"

  # Destroy the project after its resources instead of disabling interdependent APIs individually.
  disable_on_destroy = false
}

resource "google_service_account" "app" {
  for_each     = toset(["build", "api", "worker", "schedule", "push"])
  project      = local.project
  account_id   = "news-${each.key}"
  display_name = "News Radar ${each.key}"
  depends_on   = [google_project_service.api]
}

resource "google_project_iam_member" "project_roles" {
  for_each = {
    "roles/logging.logWriter" = "build"
    "roles/datastore.viewer"  = "api"
    "roles/datastore.user"    = "worker"
    "roles/bigquery.jobUser"  = "api"
  }
  project = local.project
  role    = each.key
  member  = google_service_account.app[each.value].member
}

resource "google_project_iam_custom_role" "classify" {
  project     = local.project
  role_id     = "newsRadarClassifier"
  title       = "News Radar classifier"
  permissions = ["aiplatform.endpoints.predict"]
  depends_on  = [google_project_service.api]
}

resource "google_project_iam_member" "classify" {
  project = local.project
  role    = google_project_iam_custom_role.classify.name
  member  = google_service_account.app["worker"].member
}
