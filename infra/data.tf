resource "google_firestore_database" "db" {
  project         = local.project
  name            = "(default)"
  location_id     = var.region
  type            = "FIRESTORE_NATIVE"
  deletion_policy = "DELETE"
  depends_on      = [google_project_service.api]
}

resource "google_firestore_field" "expiration" {
  project    = local.project
  database   = google_firestore_database.db.name
  collection = "articles"
  field      = "expires"
  # Activation of a TTL policy is asynchronous and can take several hours.
  # Destroy the parent database instead of waiting for a separate TTL reset.
  deletion_policy = "ABANDON"
  skip_wait       = true
  ttl_config {}
  index_config {}
}

resource "google_bigquery_dataset" "radar" {
  project                    = local.project
  dataset_id                 = "radar"
  location                   = var.region
  delete_contents_on_destroy = true
  depends_on                 = [google_project_service.api]
}

resource "google_bigquery_table" "events" {
  project             = local.project
  dataset_id          = google_bigquery_dataset.radar.dataset_id
  table_id            = "events"
  deletion_protection = false
  schema = jsonencode([
    { name = "article_id", type = "STRING", mode = "REQUIRED" },
    { name = "source", type = "STRING", mode = "REQUIRED" },
    { name = "ts", type = "INTEGER", mode = "REQUIRED" }
  ])

  time_partitioning {
    type          = "DAY"
    expiration_ms = 8 * 86400000
  }
}

resource "google_bigquery_dataset_iam_member" "events" {
  for_each = {
    api    = "roles/bigquery.dataViewer"
    worker = "roles/bigquery.dataEditor"
  }
  project    = local.project
  dataset_id = google_bigquery_dataset.radar.dataset_id
  role       = each.value
  member     = google_service_account.app[each.key].member
}
