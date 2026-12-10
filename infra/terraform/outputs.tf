output "bucket_name" {
  description = "Set as S3_BUCKET for the API and worker."
  value       = aws_s3_bucket.catalogues.bucket
}

output "queue_url" {
  description = "Set as SQS_QUEUE_URL for the API and worker."
  value       = aws_sqs_queue.ingestion.url
}

output "dead_letter_queue_url" {
  description = "Messages that failed max_receive_count times end up here."
  value       = aws_sqs_queue.dead_letter.url
}

output "worker_policy_arn" {
  description = "Attach to the role or user the API and worker run as."
  value       = aws_iam_policy.worker.arn
}
