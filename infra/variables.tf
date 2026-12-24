variable "target_account_id" {
  type        = string
  description = "Explicit account allowlist for any real plan. Mock tests use a fictional ID."
  validation {
    condition     = can(regex("^[0-9]{12}$", var.target_account_id))
    error_message = "Supply a 12-digit account ID."
  }
}

variable "region" {
  type    = string
  default = "us-east-1"
}
