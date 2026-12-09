"""
Thin boto3 wrappers for the catalogue bucket and the job queue.

The endpoint comes from settings (``AWS_ENDPOINT_URL``): LocalStack is usually
``http://localhost:4566``; unset means real AWS. Credentials come from the
standard AWS environment variables, never from code or git.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from app.core.config import settings


def _client(service: str) -> Any:
    import boto3  # imported lazily: only cloud mode needs it

    return boto3.client(
        service,
        region_name=settings.aws_region,
        endpoint_url=settings.aws_endpoint_url or None,
    )


class CatalogueStore:
    """Uploaded catalogues in S3 under ``uploads/<job_id>/<filename>``."""

    def __init__(self, bucket: str | None = None, client: Any = None) -> None:
        self.bucket = bucket or settings.s3_bucket
        self.s3 = client or _client("s3")

    def put(self, job_id: str, filename: str, content: bytes) -> str:
        safe_name = filename.replace("/", "_").replace("\\", "_") or "upload.csv"
        key = f"uploads/{job_id}/{safe_name}"
        self.s3.put_object(Bucket=self.bucket, Key=key, Body=content)
        return key

    def get(self, key: str) -> bytes:
        return self.s3.get_object(Bucket=self.bucket, Key=key)["Body"].read()


@dataclass
class QueueMessage:
    body: dict[str, Any]
    receipt_handle: str
    receive_count: int


class JobQueue:
    """The SQS queue that carries one message per uploaded catalogue."""

    def __init__(self, queue_url: str | None = None, client: Any = None) -> None:
        self.sqs = client or _client("sqs")
        self.url = queue_url or settings.sqs_queue_url or self.sqs.get_queue_url(QueueName=settings.sqs_queue_name)["QueueUrl"]

    def send(self, body: dict[str, Any]) -> str:
        return self.sqs.send_message(QueueUrl=self.url, MessageBody=json.dumps(body))["MessageId"]

    def receive(self, max_messages: int = 1, wait_s: int = 10, visibility_s: int | None = None) -> list[QueueMessage]:
        """Long-poll for up to ``max_messages`` (each stays invisible to other workers)."""
        kwargs: dict[str, Any] = {
            "QueueUrl": self.url,
            "MaxNumberOfMessages": max(1, min(max_messages, 10)),
            "WaitTimeSeconds": max(0, min(wait_s, 20)),
            "MessageSystemAttributeNames": ["ApproximateReceiveCount"],
        }
        if visibility_s is not None:
            kwargs["VisibilityTimeout"] = visibility_s
        response = self.sqs.receive_message(**kwargs)
        return [
            QueueMessage(
                body=json.loads(m["Body"]),
                receipt_handle=m["ReceiptHandle"],
                receive_count=int(m.get("Attributes", {}).get("ApproximateReceiveCount", 1)),
            )
            for m in response.get("Messages", [])
        ]

    def delete(self, message: QueueMessage) -> None:
        self.sqs.delete_message(QueueUrl=self.url, ReceiptHandle=message.receipt_handle)

    def depth(self) -> int:
        attributes = self.sqs.get_queue_attributes(
            QueueUrl=self.url, AttributeNames=["ApproximateNumberOfMessages", "ApproximateNumberOfMessagesNotVisible"]
        )["Attributes"]
        return int(attributes["ApproximateNumberOfMessages"]) + int(attributes["ApproximateNumberOfMessagesNotVisible"])
