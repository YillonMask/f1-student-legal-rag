variable "project_id" {
  description = "The GCP project ID"
  type        = string
  default     = "836871223220"
}

variable "region" {
  description = "The GCP region"
  type        = string
  default     = "us-central1"
}

variable "zone" {
  description = "The GCP zone"
  type        = string
  default     = "us-central1-a"
}

variable "machine_type" {
  description = "The machine type for the instance"
  type        = string
  default     = "g2-standard-4"
}

variable "gpu_type" {
  description = "The GPU type"
  type        = string
  default     = "nvidia-l4"
}
