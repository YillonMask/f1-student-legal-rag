variable "project_id" {
  description = "The GCP project ID"
  type        = string
  default     = "836871223220"
}

variable "region" {
  description = "The GCP region"
  type        = string
  default     = "us-west1"
}

variable "zone" {
  description = "The GCP zone"
  type        = string
  default     = "us-west1-b"
}

variable "machine_type" {
  description = "The machine type for the instance"
  type        = string
  default     = "n1-standard-4"
}

variable "gpu_type" {
  description = "The GPU type"
  type        = string
  default     = "nvidia-tesla-t4"
}
