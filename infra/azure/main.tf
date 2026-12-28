resource "azurerm_resource_group" "this" {
  name     = "${var.name}-rg"
  location = var.location
}

# --- Network: the database has no public address. ---
resource "azurerm_virtual_network" "this" {
  name                = "${var.name}-vnet"
  location            = azurerm_resource_group.this.location
  resource_group_name = azurerm_resource_group.this.name
  address_space       = ["10.20.0.0/16"]
}

resource "azurerm_subnet" "apps" {
  name                 = "apps"
  resource_group_name  = azurerm_resource_group.this.name
  virtual_network_name = azurerm_virtual_network.this.name
  address_prefixes     = ["10.20.0.0/23"]

  delegation {
    name = "container-apps"
    service_delegation {
      name    = "Microsoft.App/environments"
      actions = ["Microsoft.Network/virtualNetworks/subnets/join/action"]
    }
  }
}

resource "azurerm_subnet" "db" {
  name                 = "db"
  resource_group_name  = azurerm_resource_group.this.name
  virtual_network_name = azurerm_virtual_network.this.name
  address_prefixes     = ["10.20.2.0/28"]

  delegation {
    name = "postgres"
    service_delegation {
      name    = "Microsoft.DBforPostgreSQL/flexibleServers"
      actions = ["Microsoft.Network/virtualNetworks/subnets/join/action"]
    }
  }
}

resource "azurerm_private_dns_zone" "db" {
  name                = "${var.name}.private.postgres.database.azure.com"
  resource_group_name = azurerm_resource_group.this.name
}

resource "azurerm_private_dns_zone_virtual_network_link" "db" {
  name                  = "db"
  resource_group_name   = azurerm_resource_group.this.name
  private_dns_zone_name = azurerm_private_dns_zone.db.name
  virtual_network_id    = azurerm_virtual_network.this.id
}

# --- PostgreSQL with pgvector ---
resource "random_password" "db" {
  length  = 32
  special = false # safe inside a connection URL
}

resource "azurerm_postgresql_flexible_server" "this" {
  name                          = "${var.name}-pg"
  resource_group_name           = azurerm_resource_group.this.name
  location                      = azurerm_resource_group.this.location
  version                       = "16"
  sku_name                      = "B_Standard_B1ms"
  storage_mb                    = 32768
  backup_retention_days         = 7
  public_network_access_enabled = false
  delegated_subnet_id           = azurerm_subnet.db.id
  private_dns_zone_id           = azurerm_private_dns_zone.db.id
  administrator_login           = "provenant"
  administrator_password        = random_password.db.result

  depends_on = [azurerm_private_dns_zone_virtual_network_link.db]

  lifecycle {
    ignore_changes = [zone]
  }
}

# Azure blocks CREATE EXTENSION until the extension is on this list.
resource "azurerm_postgresql_flexible_server_configuration" "extensions" {
  name      = "azure.extensions"
  server_id = azurerm_postgresql_flexible_server.this.id
  value     = "VECTOR"
}

resource "azurerm_postgresql_flexible_server_database" "this" {
  name      = "provenant"
  server_id = azurerm_postgresql_flexible_server.this.id
}

# --- Container Apps ---
resource "azurerm_log_analytics_workspace" "this" {
  name                = "${var.name}-logs"
  location            = azurerm_resource_group.this.location
  resource_group_name = azurerm_resource_group.this.name
  sku                 = "PerGB2018"
  retention_in_days   = 30
  daily_quota_gb      = 0.15 # stays inside the free monthly ingestion grant
}

resource "azurerm_container_app_environment" "this" {
  name                       = "${var.name}-env"
  location                   = azurerm_resource_group.this.location
  resource_group_name        = azurerm_resource_group.this.name
  log_analytics_workspace_id = azurerm_log_analytics_workspace.this.id
  infrastructure_subnet_id   = azurerm_subnet.apps.id

  workload_profile {
    name                  = "Consumption"
    workload_profile_type = "Consumption"
  }
}

locals {
  dsn = "postgresql://provenant:${random_password.db.result}@${azurerm_postgresql_flexible_server.this.fqdn}:5432/${azurerm_postgresql_flexible_server_database.this.name}?sslmode=require"
}

resource "azurerm_container_app" "api" {
  name                         = "${var.name}-api"
  container_app_environment_id = azurerm_container_app_environment.this.id
  resource_group_name          = azurerm_resource_group.this.name
  revision_mode                = "Single"
  workload_profile_name        = "Consumption"

  lifecycle {
    precondition {
      condition     = !var.public_ingress || length(var.allowed_cidrs) > 0
      error_message = "public_ingress needs allowed_cidrs: the API has no authentication."
    }
  }

  secret {
    name  = "pg-dsn"
    value = local.dsn
  }

  ingress {
    external_enabled           = var.public_ingress
    target_port                = 8340
    allow_insecure_connections = false

    traffic_weight {
      latest_revision = true
      percentage      = 100
    }

    dynamic "ip_security_restriction" {
      for_each = var.allowed_cidrs
      content {
        name             = "allow-${ip_security_restriction.key}"
        action           = "Allow"
        ip_address_range = ip_security_restriction.value
      }
    }
  }

  template {
    min_replicas = 0 # scale to zero: no request, no compute charge
    max_replicas = 2

    container {
      name   = "api"
      image  = var.image
      cpu    = 1.0
      memory = "2Gi"

      env {
        name        = "PROVENANT_PG_DSN"
        secret_name = "pg-dsn"
      }

      startup_probe {
        transport               = "HTTP"
        port                    = 8340
        path                    = "/health"
        failure_count_threshold = 10
        interval_seconds        = 10
      }

      liveness_probe {
        transport = "HTTP"
        port      = 8340
        path      = "/health"
      }
    }
  }
}

# Start it by hand after the first apply: it downloads the public dataset and fills pgvector.
resource "azurerm_container_app_job" "load" {
  name                         = "${var.name}-load"
  location                     = azurerm_resource_group.this.location
  resource_group_name          = azurerm_resource_group.this.name
  container_app_environment_id = azurerm_container_app_environment.this.id
  replica_timeout_in_seconds   = 3600
  workload_profile_name        = "Consumption"

  manual_trigger_config {
    parallelism              = 1
    replica_completion_count = 1
  }

  secret {
    name  = "pg-dsn"
    value = local.dsn
  }

  template {
    container {
      name    = "load"
      image   = var.image
      cpu     = 2.0
      memory  = "4Gi"
      command = ["sh", "-c", "python scripts/download_dataset.py && python scripts/pg_load.py"]

      env {
        name        = "PROVENANT_PG_DSN"
        secret_name = "pg-dsn"
      }
    }
  }
}
