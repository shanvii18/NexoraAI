# Infrastructure: event-driven ingestion (S3 → SQS → workers)

`terraform/` describes the AWS resources that queue mode uses:

| Resource | Why |
|---|---|
| S3 bucket (private, encrypted, uploads expire after 30 days) | Stores each uploaded catalogue under `uploads/<job_id>/` |
| SQS queue (long polling, 15 min visibility timeout) | One message per catalogue; workers compete for messages |
| Dead-letter queue (`maxReceiveCount = 3`) | A catalogue that fails three times is parked for inspection instead of retrying forever |
| IAM policy | Only the five S3/SQS calls the code makes, scoped to this bucket and queue |

**Status:** the Terraform is checked with `terraform fmt` and `terraform validate` in CI.
The application code is tested against **moto** (an in-process AWS emulator) in
`backend/tests/validate_cloud.py`. It is written to work against **LocalStack**
through `AWS_ENDPOINT_URL`, but that path has not been run yet. Nothing here is
deployed to AWS.

## Run it locally with LocalStack (free; needs Docker)

```powershell
docker run --rm -d -p 4566:4566 --name localstack localstack/localstack
cd infra\terraform
terraform init
terraform apply -auto-approve          # creates bucket, queue, DLQ, policy on LocalStack
```

Then in `backend\.env`:

```env
QUEUE_ENABLED=true
AWS_ENDPOINT_URL=http://localhost:4566
AWS_ACCESS_KEY_ID=test
AWS_SECRET_ACCESS_KEY=test
```

Start the API as usual, and one or more workers in other terminals:

```powershell
cd backend
.venv\Scripts\python.exe -m app.worker
```

Upload with `POST /api/jobs` (returns `202` and a `job_id`), then poll `GET /api/jobs/<job_id>`.

## Scaling

Workers share the queue, so throughput scales by starting more of them.
`scripts/scaling_benchmark.py` measures how far that holds; see
`results/scaling.md`.
