# No Google credentials, infrastructure, or live endpoints are used in these tests.
mock_provider "google" {
  mock_resource "google_service_account" {
    defaults = {
      email  = "fake@news-radar-abcdef123456.iam.gserviceaccount.com"
      member = "serviceAccount:fake@news-radar-abcdef123456.iam.gserviceaccount.com"
    }
  }
  mock_resource "google_cloud_run_v2_service" {
    defaults = { uri = "https://example.run.app" }
  }
}

mock_provider "random" {
  mock_resource "random_id" {
    defaults = { hex = "abcdef123456" }
  }
}

variables {
  billing_account = "ABCDEF-123456-ABCDEF"
  user_email      = "student@example.org"
}

run "bootstrap" {
  command = apply
  assert {
    condition     = output.project_id == "news-radar-abcdef123456" && google_project.radar.deletion_policy == "DELETE"
    error_message = "Bootstrap should prepare an isolated, deletable project."
  }
  assert {
    condition     = length(google_cloud_run_v2_service.app) == 0 && length(google_cloud_scheduler_job.collect) == 0 && output.api_url == ""
    error_message = "Never deploy or schedule a service before publishing an image."
  }
  assert {
    condition     = google_storage_bucket.staging.force_destroy && google_storage_bucket.staging.soft_delete_policy[0].retention_duration_seconds == 0 && google_storage_bucket.staging.public_access_prevention == "enforced"
    error_message = "Build staging must be private and disposable."
  }
}

run "deploy" {
  command = apply
  variables {
    image = "europe-west1-docker.pkg.dev/news-radar-abcdef123456/radar/news:demo"
  }

  assert {
    condition = length(google_cloud_run_v2_service.app) == 2 && alltrue([
      for service in google_cloud_run_v2_service.app :
      !service.invoker_iam_disabled && !service.deletion_protection &&
      service.scaling[0].min_instance_count == 0 && service.scaling[0].max_instance_count == 1 &&
      service.template[0].containers[0].resources[0].cpu_idle
    ])
    error_message = "Both services must be private, deletable and able to scale to zero."
  }

  assert {
    condition = alltrue([
      for invoker in google_cloud_run_v2_service_iam_member.invoke :
      !contains(["allUsers", "allAuthenticatedUsers"], invoker.member)
    ])
    error_message = "Public invocation is forbidden."
  }

  assert {
    condition = (
      google_cloud_scheduler_job.collect[0].http_target[0].uri == "${output.api_url}/api/collect" &&
      google_cloud_scheduler_job.collect[0].http_target[0].oidc_token[0].audience == output.api_url &&
      google_pubsub_subscription.worker[0].push_config[0].push_endpoint == "${google_cloud_run_v2_service.app["worker"].uri}/api/push" &&
      google_pubsub_subscription.worker[0].push_config[0].oidc_token[0].audience == google_cloud_run_v2_service.app["worker"].uri
    )
    error_message = "OIDC uses the base URI, while requests must target the correct handler."
  }
}

run "publish" {
  command = apply
  variables {
    image            = "europe-west1-docker.pkg.dev/news-radar-abcdef123456/radar/news:demo"
    public_dashboard = true
  }
  assert {
    condition = (
      google_cloud_run_v2_service.reader[0].invoker_iam_disabled &&
      google_cloud_run_v2_service.reader[0].scaling[0].max_instance_count == 1 &&
      google_cloud_run_v2_service.reader[0].scaling[0].min_instance_count == 0 &&
      alltrue([for app in google_cloud_run_v2_service.app : !app.invoker_iam_disabled]) &&
      google_cloud_run_v2_service_iam_member.reader[0].name == "news-api" &&
      google_cloud_run_v2_service_iam_member.reader[0].role == "roles/run.invoker" &&
      output.public_url == google_cloud_run_v2_service.reader[0].uri
    )
    error_message = "Only the optional read-only service may allow anonymous users."
  }
}

run "monitoring" {
  command = plan
  assert {
    condition = (
      google_project_service.api["monitoring"].service == "monitoring.googleapis.com" &&
      length(google_logging_metric.news) == 3 &&
      alltrue([for name, metric in google_logging_metric.news :
        strcontains(metric.filter, "jsonPayload.event=\"${name}\"") &&
        strcontains(metric.filter, name == "articles_analyzed" ? "news-worker" : "news-api") &&
        metric.metric_descriptor[0].metric_kind == "DELTA" &&
        metric.label_extractors.publisher == "EXTRACT(jsonPayload.source)"
      ])
    )
    error_message = "Counters must match application events on the correct Cloud Run service and group by publisher."
  }
  assert {
    condition = alltrue([for name in keys(google_logging_metric.news) :
      strcontains(google_monitoring_dashboard.pipeline.dashboard_json, "logging.googleapis.com/user/${name}")
    ])
    error_message = "The monitoring dashboard must include all three counters."
  }
}

run "vertex_worker" {
  command = plan
  variables {
    image = "europe-west1-docker.pkg.dev/news-radar-abcdef123456/radar/news:demo"
  }
  assert {
    condition = (
      google_project_service.api["aiplatform"].service == "aiplatform.googleapis.com" &&
      toset(google_project_iam_custom_role.classify.permissions) == toset(["aiplatform.endpoints.predict"]) &&
      alltrue([for name, service in google_cloud_run_v2_service.app :
      contains([for env in service.template[0].containers[0].env : env.name], "USE_VERTEX") == (name == "worker")])
    )
    error_message = "Only the worker should enable classification using a prediction-only role."
  }
}
