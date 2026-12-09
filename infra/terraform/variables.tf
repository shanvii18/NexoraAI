variable "use_localstack" {
  description = "Target LocalStack on localhost instead of a real AWS account."
  type        = bool
  default     = true
}

variable "localstack_endpoint" {
  description = "LocalStack edge endpoint."
  type        = string
  default     = "http://localhost:4566"
}

variable "region" {
  description = "AWS region (matches AWS_REGION in backend/.env)."
  type        = string
  default     = "us-east-1"
}

variable "bucket_name" {
  description = "Bucket for uploaded catalogues (matches S3_BUCKET)."
  type        = string
  default     = "nexora-catalogues"
}

variable "queue_name" {
  description = "Ingestion queue name (matches SQS_QUEUE_NAME); the DLQ gets a -dlq suffix."
  type        = string
  default     = "nexora-ingestion"
}

variable "visibility_timeout_seconds" {
  description = "How long a message stays hidden while a worker processes it. Must exceed the longest catalogue run."
  type        = number
  default     = 900
}

variable "max_receive_count" {
  description = "Deliveries before a failing message moves to the dead-letter queue."
  type        = number
  default     = 3

  validation {
    condition     = var.max_receive_count >= 1 && var.max_receive_count <= 10
    error_message = "max_receive_count must be between 1 and 10."
  }
}

variable "upload_retention_days" {
  description = "Days to keep uploaded catalogues in S3."
  type        = number
  default     = 30
}
