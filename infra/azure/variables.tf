variable "name" {
  description = "Prefix for every resource name."
  type        = string
  default     = "provenant"
}

variable "location" {
  description = "Azure region. infra/azure/cost.py prices the same region."
  type        = string
  default     = "uksouth"
}

variable "image" {
  description = "Container image with the Dockerfile at the repo root, in a registry that the app can pull."
  type        = string
}

variable "public_ingress" {
  description = "false: only other apps in the same Container Apps environment reach the API. It has no authentication."
  type        = bool
  default     = false
}

variable "allowed_cidrs" {
  description = "When public_ingress is true, only these source ranges reach the API."
  type        = list(string)
  default     = []

  validation {
    condition     = alltrue([for c in var.allowed_cidrs : !endswith(c, "/0")])
    error_message = "A /0 range would open an unauthenticated API to the whole internet."
  }
}
