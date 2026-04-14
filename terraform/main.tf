provider "google" {
  project = var.project_id
  region  = var.region
  zone    = var.zone
}

resource "google_compute_network" "rag_network" {
  name                    = "rag-vpc"
  auto_create_subnetworks = "true"
}

resource "google_compute_firewall" "allow_http" {
  name    = "allow-http"
  network = google_compute_network.rag_network.name

  allow {
    protocol = "tcp"
    ports    = ["80"]
  }

  source_ranges = ["0.0.0.0/0"]
  target_tags   = ["http-server"]
}

resource "google_compute_firewall" "allow_ssh" {
  name    = "allow-ssh"
  network = google_compute_network.rag_network.name

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }

  source_ranges = ["0.0.0.0/0"]
}

resource "google_compute_instance" "rag_instance" {
  name         = "rag-server"
  machine_type = var.machine_type
  zone         = var.zone
  tags         = ["http-server"]

  boot_disk {
    initialize_params {
      # Deep Learning VM image with CUDA 12.1 and Ubuntu 22.04
      # Pre-installed with Docker, Nvidia drivers, and container toolkit
      image = "projects/deeplearning-platform-release/global/images/family/common-cu128-ubuntu-2204-nvidia-570"
      size  = 100
      type  = "pd-balanced"
    }
  }

  guest_accelerator {
    type  = var.gpu_type
    count = 1
  }

  # Ensure the instance starts on host maintenance for GPUs
  scheduling {
    on_host_maintenance = "TERMINATE"
    automatic_restart   = true
  }

  network_interface {
    network = google_compute_network.rag_network.name
    access_config {
      # Ephemeral public IP
    }
  }

  metadata = {
    install-nvidia-driver = "True"
  }

  metadata_startup_script = file("${path.module}/startup.sh")

  # Add service account to allow instance to connect to GCP services if needed
  service_account {
    scopes = ["cloud-platform"]
  }
}
