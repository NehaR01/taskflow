# Runs the app container locally with Docker. No cloud account needed.
terraform {
  required_providers {
    docker = {
      source  = "kreuzwerker/docker"
      version = "~> 3.0"
    }
  }
}

provider "docker" {}

resource "docker_image" "app" {
  name = "devops-tasks:terraform"
  build {
    context = "${path.module}/.."
  }
}

resource "docker_container" "app" {
  name  = "task-app-terraform"
  image = docker_image.app.image_id
  ports {
    internal = 5000
    external = 8082
  }
}
