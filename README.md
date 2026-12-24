# SQS Lambda DynamoDB Lab

**English** · [Português (Brasil)](README.pt-BR.md)

[![SQS Lambda CI](https://github.com/PedroOliveira15/sqs-lambda-dynamodb-lab/actions/workflows/verify.yml/badge.svg?branch=main&event=push)](https://github.com/PedroOliveira15/sqs-lambda-dynamodb-lab/actions/workflows/verify.yml)

A batch of network readings can contain valid records, retries and conflicting data. This **Python 3.12 Lambda** returns the SQS message IDs that need another attempt. It uses a separate business key to keep duplicate deliveries from overwriting a reading in DynamoDB.

**Reproduced locally** · Six simultaneous deliveries of the same reading succeeded and left one item in DynamoDB Local. In a mixed batch, two valid readings persisted and the single invalid delivery was returned for retry.

[Handler](handler.py) · [Integration tests](test_handler.py) · [Test evidence](docs/verification.md) · [Security boundaries](SECURITY.md)

```mermaid
flowchart LR
    Q["SQS · standard queue"] -->|Batch| L["Lambda · Python 3.12"]
    L -->|Conditional write| D["DynamoDB · eventId"]
    L -.->|Failed message IDs| Q
    Q -->|After 5 receives| F["Dead-letter queue"]
```

The diagram shows the Terraform target. The local harness calls the packaged handler with synthetic SQS events and uses a real DynamoDB Local process. It does not invoke a managed queue or a hosted Lambda runtime.

## 1. Download the project

[Download the ZIP](https://github.com/PedroOliveira15/sqs-lambda-dynamodb-lab/archive/refs/heads/main.zip), extract it and open a terminal in `sqs-lambda-dynamodb-lab-main`. If you use Git, run these commands.

```sh
git clone https://github.com/PedroOliveira15/sqs-lambda-dynamodb-lab.git
cd sqs-lambda-dynamodb-lab
```

## 2. Build the Lambda ZIP and test it

Install **Docker with Linux containers, BuildKit and Compose v2+** and **PowerShell 7.4+**. Start Docker and open a terminal in the directory containing `Dockerfile`. The first run downloads pinned images and Python dependencies. No host Python installation or AWS credentials are required.

```sh
docker compose version
pwsh -NoProfile -NonInteractive -File ./scripts/verify.ps1
```

The [script](scripts/verify.ps1) exports `build/ingest.zip`, prints its SHA-256 and launches a private Docker network with no published ports. The [test runner](scripts/test_package.py) checks that the handler matches the source, extracts the ZIP and verifies that the Lambda code, boto3 and botocore load from the package. The script removes the temporary containers and data. It retains the ZIP locally.

Expect **9 tests**, `OK` and `PASS | packaged handler and SDK`. Deferred-record warnings are expected for deliberately invalid inputs. To produce only the ZIP, run `pwsh -NoProfile -File ./scripts/verify.ps1 -PackageOnly`.

## 3. Verify the infrastructure

Install [Terraform](https://developer.hashicorp.com/terraform/install) 1.9 or later in the 1.x series. CI uses 1.17.3. Build the ZIP in step 2 first. Run these commands from the project root. Initialization downloads the provider selected by the [lock file](infra/.terraform.lock.hcl).

```sh
terraform -chdir=infra fmt -check -recursive
terraform -chdir=infra init -backend=false -input=false -lockfile=readonly
terraform -chdir=infra validate
terraform -chdir=infra test -no-color
```

The [tests](infra/tests/safety.tftest.hcl) use a [mock AWS provider](https://developer.hashicorp.com/terraform/language/tests/mocking) with `command = plan`. They require no credentials. The [read-only workflow](.github/workflows/verify.yml) runs on pushes and pull requests to `main` and on manual dispatch. Do not run `terraform apply` to try this lab. Provisioning real resources can incur charges.

Expect **5 passed, 0 failed**. The [configuration](infra/ingest.tf) hashes the ZIP, scopes the table permission to `PutItem`, encrypts both queues and keeps the event source mapping disabled. The mock plans check that the failure queue accepts redrive from the ingestion queue only.

## 4. Understand the two IDs

Each SQS record has a `messageId`. The JSON in its `body` contains the business `eventId`.

```json
{"eventId":"evt-07","deviceId":"ont-07","latencyMs":325}
```

| Delivery | Reading | Result |
| --- | --- | --- |
| `delivery-1` | `evt-07`, 325 ms | Store `ONT-07` with status `DEGRADED`. |
| `delivery-2` | `evt-08`, −1 ms | Reject the measurement and return its SQS ID. |
| `delivery-3` | `evt-07`, 325 ms | Acknowledge the normalized duplicate without overwriting the item. |

The [partial batch response](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-errorhandling.html) for this example identifies one delivery.

```json
{"batchItemFailures":[{"itemIdentifier":"delivery-2"}]}
```

If a delivery reuses `evt-07` with a different measurement, the conditional write preserves the original and the handler reports the conflicting delivery. When the remaining invocation budget drops below eight seconds, the handler defers unprocessed records. The queue configuration sends persistent failures to a dead-letter queue after five receives. Actual redelivery timing and IAM enforcement still need a separate cloud test.
