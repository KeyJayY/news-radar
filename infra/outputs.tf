output "project_id" {
  value = local.project
}

output "region" {
  value = var.region
}

output "image_base" {
  value = "${google_artifact_registry_repository.images.registry_uri}/news"
}

output "build_sa" {
  value = google_service_account.app["build"].email
}

output "staging_bucket" {
  value = google_storage_bucket.staging.name
}

output "api_url" {
  value = local.deploy ? google_cloud_run_v2_service.app["api"].uri : ""
}

output "deployed_image" {
  value = var.image
}
