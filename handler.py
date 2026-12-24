"""Ingest SQS standard-queue batches without overwriting a previous reading."""

import json
import logging
import os
import re
from functools import cache

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

LOG = logging.getLogger(__name__)
IDENTIFIER = re.compile(r"[A-Za-z0-9_-]{1,64}")


@cache
def database():
    return boto3.client(
        "dynamodb",
        config=Config(connect_timeout=1, read_timeout=2, retries={"total_max_attempts": 2}),
    )


def unique_object(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate key")
    return fields


def normalize(body):
    if not isinstance(body, str) or len(body.encode("utf-8")) > 4096:
        raise ValueError("invalid message size")
    event = json.loads(body, object_pairs_hook=unique_object)
    if not isinstance(event, dict) or set(event) != {"eventId", "deviceId", "latencyMs"}:
        raise ValueError("unexpected fields")
    for key in ("eventId", "deviceId"):
        if not isinstance(event[key], str) or not IDENTIFIER.fullmatch(event[key]):
            raise ValueError("invalid identifier")
    latency = event["latencyMs"]
    if type(latency) is not int or not 0 <= latency <= 60_000:
        raise ValueError("invalid measurement")
    return {
        "eventId": {"S": event["eventId"]},
        "deviceId": {"S": event["deviceId"].upper()},
        "latencyMs": {"N": str(latency)},
        "status": {"S": "DEGRADED" if latency >= 250 else "HEALTHY"},
    }


def persist(client, table, item):
    try:
        client.put_item(
            TableName=table,
            Item=item,
            ConditionExpression="attribute_not_exists(eventId)",
            ReturnValuesOnConditionCheckFailure="ALL_OLD",
        )
    except ClientError as error:
        # A repeated business event is safe. A reused ID with different data is not.
        if error.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        if error.response.get("Item") != item:
            raise ValueError("conflicting event") from error


def handler(event, context):
    table = os.environ["TABLE_NAME"]
    client = database()
    failures = []
    for record in event["Records"]:
        # Leave time for the partial response if the next SDK call and its retry could overrun.
        if context is not None and context.get_remaining_time_in_millis() < 8_000:
            failures.append({"itemIdentifier": record["messageId"]})
            continue
        try:
            persist(client, table, normalize(record.get("body")))
        except (ValueError, RecursionError, BotoCoreError, ClientError) as error:
            # Never log the raw body or the previous item returned by DynamoDB.
            LOG.warning("Record deferred (%s)", type(error).__name__)
            failures.append({"itemIdentifier": record["messageId"]})
    return {"batchItemFailures": failures}
