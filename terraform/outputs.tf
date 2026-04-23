output "instance_ip" {
  description = "The public IP address of the RAG server"
  value       = google_compute_instance.rag_instance.network_interface[0].access_config[0].nat_ip
}
output "instance_zone" {
  description = "The zone of the RAG server"
  value       = google_compute_instance.rag_instance.zone
}
