# Local verification · 24 Dec 2026 UTC

The [packaging check](../scripts/test_package.py) verified the handler bytes, extracted the ZIP and checked the import paths for the handler, boto3 and botocore. The test container used a fresh DynamoDB Local table and synthetic SQS records.

| [Integration case](../test_handler.py) | Observed result |
| --- | --- |
| Mixed batch | The 249 ms and 250 ms readings were stored as `HEALTHY` and `DEGRADED`. Only the negative measurement failed. |
| Reused ID | An identical replay succeeded. A different value preserved the original item. |
| Six concurrent deliveries | All six returned empty failure lists. The stored item matched the original reading. |
| Malformed input | Invalid JSON, duplicate keys, oversize input, a list, a boolean and a fraction were rejected. |
| Low time budget | The completed record stayed committed. Only the outstanding delivery was deferred. |
| SDK connection failure | A simulated connection failure returned the delivery ID. The retry succeeded against the local database. |
| Unexpected field | The failure identified the delivery rather than the business key. |
| Log redaction | The warning omitted the original and conflicting values, event ID, device and delivery ID. |
| Range and normalization | Both limits, 0 and 60,000 ms, passed. 60,001 ms failed. Case-only device changes did not create conflicts. |

**9 Python tests passed.** The [five Terraform plan tests](../infra/tests/safety.tftest.hcl) passed with a mocked AWS provider. They cover batch settings and encryption, queue redrive, restricted writer permissions, the ZIP hash and rejection of an unrestricted account ID.

No AWS resources were provisioned. The test calls the handler directly. SQS polling, dead-letter delivery, hosted runtime behavior and IAM enforcement were outside the run.

[Run the checks](../README.md#2-build-the-lambda-zip-and-test-it) · [Como executar](../README.pt-BR.md#2-gere-o-zip-da-lambda-e-teste-o-pacote)
