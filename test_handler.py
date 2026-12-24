"""Run only against the DynamoDB Local service on the private Compose network."""

import json
import os
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch
from uuid import uuid4

import boto3
from botocore.config import Config
from botocore.exceptions import EndpointConnectionError

import handler


def message(delivery, event, latency=250):
    return {"messageId": delivery, "body": json.dumps(
        {"eventId": event, "deviceId": "ont-01", "latencyMs": latency}
    )}


class IngestTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = boto3.client(
            "dynamodb", endpoint_url="http://dynamo:8000", region_name="us-east-1",
            aws_access_key_id="local", aws_secret_access_key="local",
            config=Config(connect_timeout=1, read_timeout=3, retries={"total_max_attempts": 1}),
        )
        for attempt in range(30):
            try:
                cls.client.list_tables()
                break
            except EndpointConnectionError:
                if attempt == 29:
                    raise
                time.sleep(0.5)
        cls.table = "readings-" + uuid4().hex
        cls.client.create_table(
            TableName=cls.table,
            KeySchema=[{"AttributeName": "eventId", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "eventId", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        cls.addClassCleanup(cls.client.delete_table, TableName=cls.table)
        cls.enterClassContext(patch.dict(os.environ, TABLE_NAME=cls.table))
        cls.enterClassContext(patch.object(handler, "database", return_value=cls.client))

    def send(self, *records):
        return handler.handler({"Records": records}, None)["batchItemFailures"]

    def read(self, event):
        return self.client.get_item(
            TableName=self.table, Key={"eventId": {"S": event}}, ConsistentRead=True
        ).get("Item")

    def test_partial_batch_and_threshold(self):
        failures = self.send(message("one", "e1", 249), message("bad", "e2", -1), message("two", "e3"))
        self.assertEqual(failures, [{"itemIdentifier": "bad"}])
        self.assertEqual(self.read("e1")["status"]["S"], "HEALTHY")
        self.assertIsNone(self.read("e2"))
        self.assertEqual(self.read("e3")["status"]["S"], "DEGRADED")
        self.assertEqual(self.read("e3")["deviceId"]["S"], "ONT-01")

    def test_different_delivery_ids_do_not_overwrite_the_first_event(self):
        self.assertEqual(self.send(message("a", "e4"), message("b", "e4")), [])
        self.assertEqual(self.send(message("c", "e4", 11)), [{"itemIdentifier": "c"}])
        self.assertEqual(self.read("e4")["latencyMs"]["N"], "250")

    def test_concurrent_replays(self):
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(lambda i: self.send(message(str(i), "e5")), range(6)))
        self.assertEqual(results, [[]] * 6)
        self.assertEqual(self.read("e5"), handler.normalize(message("x", "e5")["body"]))

    def test_malformed_ambiguous_or_oversized_data(self):
        bodies = ['{', '[]', '{"eventId":"a","eventId":"b","deviceId":"n","latencyMs":1}',
                  ' ' * 4097, message("m", "e6", True)["body"], message("m", "e7", 1.1)["body"]]
        failures = self.send(*({"messageId": str(i), "body": body} for i, body in enumerate(bodies)))
        self.assertEqual([row["itemIdentifier"] for row in failures], list(map(str, range(len(bodies)))))

    def test_low_time_budget_returns_only_unprocessed_messages(self):
        context = Mock()
        context.get_remaining_time_in_millis.side_effect = [29_000, 4_000]
        records = [message("early", "e9"), message("late", "e10")]
        result = handler.handler({"Records": records}, context)
        self.assertEqual(result, {"batchItemFailures": [{"itemIdentifier": "late"}]})
        self.assertIsNotNone(self.read("e9"))
        self.assertIsNone(self.read("e10"))

    def test_retry_after_temporary_unavailability(self):
        event = message("retry-id", "e8")
        with patch.object(self.client, "put_item", side_effect=EndpointConnectionError(endpoint_url="local")):
            self.assertEqual(self.send(event), [{"itemIdentifier": "retry-id"}])
        self.assertIsNone(self.read("e8"))
        self.assertEqual(self.send(event), [])
        self.assertIsNotNone(self.read("e8"))

    def test_failure_response_identifies_the_delivery_not_the_business_key(self):
        failed = message("retry-this-delivery", "e11")
        failed["body"] = failed["body"][:-1] + ', "extra": 0}'
        self.assertEqual(self.send(failed), [{"itemIdentifier": "retry-this-delivery"}])
        self.assertIsNone(self.read("e11"))

    def test_failure_logs_never_include_measurements_or_identifiers(self):
        original = message("delivery-secret", "private-event", 45321)
        self.assertEqual(self.send(original), [])
        conflict = message("another-delivery", "private-event", 56789)
        with self.assertLogs(handler.LOG, level="WARNING") as captured:
            self.assertEqual(self.send(conflict), [{"itemIdentifier": "another-delivery"}])
        log = "\n".join(captured.output)
        for value in ("private-event", "another-delivery", "45321", "56789", "ont-01"):
            self.assertNotIn(value, log)

    def test_latency_boundaries_and_case_normalization(self):
        for value in (0, 60_000):
            reading = message(f"d{value}", f"edge-{value}", value)
            self.assertEqual(self.send(reading), [])
            repeated = {**reading, "body": reading["body"].replace("ont-01", "ONT-01")}
            self.assertEqual(self.send(repeated), [])
            self.assertEqual(self.read(f"edge-{value}")["latencyMs"]["N"], str(value))
        self.assertEqual(self.send(message("outside", "overflow", 60_001)),
                         [{"itemIdentifier": "outside"}])
        self.assertIsNone(self.read("overflow"))
