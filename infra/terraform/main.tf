# NEXORA event-driven ingestion: S3 bucket -> SQS queue (+ dead-letter queue)
# and a least-privilege IAM policy for the worker.
#
# Default target is LocalStack (free, local): `terraform apply` creates the
# same resources the worker code expects, on http://localhost:4566.
# Set use_localstack=false to target a real AWS account. This project has
# only been checked with `terraform validate` in CI (the app code is tested
# on moto); it has not been applied to AWS.

terraform {
  required_version = ">= 1.6"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.region

  # LocalStack accepts any credentials; real AWS uses your normal credential chain.
  access_key                  = var.use_localstack ? "test" : null
  secret_key                  = var.use_localstack ? "test" : null
  skip_credentials_validation = var.use_localstack
  skip_metadata_api_check     = var.use_localstack
  skip_requesting_account_id  = var.use_localstack
  s3_use_path_style           = var.use_localstack

  dynamic "endpoints" {
    for_each = var.use_localstack ? [1] : []
    content {
      s3  = var.localstack_endpoint
      sqs = var.localstack_endpoint
      iam = var.localstack_endpoint
      sts = var.localstack_endpoint
    }
  }

  default_tags {
    tags = {
      project = "nexora"
      managed = "terraform"
    }
  }
}

# ---------------------------------------------------------------- S3

resource "aws_s3_bucket" "catalogues" {
  bucket        = var.bucket_name
  force_destroy = var.use_localstack # never auto-empty a real bucket
}

resource "aws_s3_bucket_public_access_block" "catalogues" {
  bucket                  = aws_s3_bucket.catalogues.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "catalogues" {
  bucket = aws_s3_bucket.catalogues.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# Supplier uploads are only needed until processed: expire them.
resource "aws_s3_bucket_lifecycle_configuration" "catalogues" {
  bucket = aws_s3_bucket.catalogues.id
  rule {
    id     = "expire-uploads"
    status = "Enabled"
    filter {
      prefix = "uploads/"
    }
    expiration {
      days = var.upload_retention_days
    }
  }
}

# ---------------------------------------------------------------- SQS

resource "aws_sqs_queue" "dead_letter" {
  name                      = "${var.queue_name}-dlq"
  message_retention_seconds = 1209600 # 14 days to inspect failures
}

resource "aws_sqs_queue" "ingestion" {
  name                       = var.queue_name
  visibility_timeout_seconds = var.visibility_timeout_seconds
  receive_wait_time_seconds  = 10 # long polling: fewer empty receives
  message_retention_seconds  = 345600

  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.dead_letter.arn
    maxReceiveCount     = var.max_receive_count
  })
}

# ---------------------------------------------------------------- IAM

# Exactly what app/cloud/aws.py and app/worker.py call, nothing more.
data "aws_iam_policy_document" "worker" {
  statement {
    sid       = "ReadWriteUploads"
    actions   = ["s3:PutObject", "s3:GetObject"]
    resources = ["${aws_s3_bucket.catalogues.arn}/uploads/*"]
  }
  statement {
    sid = "ConsumeQueue"
    actions = [
      "sqs:SendMessage",
      "sqs:ReceiveMessage",
      "sqs:DeleteMessage",
      "sqs:GetQueueUrl",
      "sqs:GetQueueAttributes",
    ]
    resources = [aws_sqs_queue.ingestion.arn]
  }
}

resource "aws_iam_policy" "worker" {
  name        = "${var.queue_name}-worker"
  description = "NEXORA API and worker: upload/read catalogues, use the ingestion queue"
  policy      = data.aws_iam_policy_document.worker.json
}
