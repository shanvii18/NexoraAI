"""
Event-driven ingestion: S3 upload -> SQS message -> worker(s).

    API  POST /api/jobs   store the file in S3, record a job, send an SQS message (202)
         GET  /api/jobs/{id}  job status and result summary
    Worker (python -m app.worker): long-poll SQS, download from S3, run the
         pipeline, record the result, delete the message.

A failed job is not deleted from the queue: SQS makes it visible again after
the visibility timeout and, after ``maxReceiveCount`` attempts, moves it to a
dead-letter queue (infra/terraform). Workers scale horizontally: each one
just reads the same queue.

Everything talks to AWS through boto3 with ``AWS_ENDPOINT_URL`` taken from
the environment, so the same code runs against LocalStack, moto (tests and
the scaling benchmark) or real AWS. This project is only tested locally; it
is not deployed to AWS.
"""
