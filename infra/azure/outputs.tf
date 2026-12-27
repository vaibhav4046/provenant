output "api_fqdn" {
  description = "Host name of the API. It is internal unless public_ingress is true."
  value       = azurerm_container_app.api.ingress[0].fqdn
}

output "load_job" {
  description = "Run once: az containerapp job start -n <this> -g <resource group>"
  value       = azurerm_container_app_job.load.name
}
