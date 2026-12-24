mock_provider "aws" {}

variables {
  target_account_id = "123456789012"
}

override_resource {
  target          = aws_sqs_queue.readings
  override_during = plan
  values = {
    arn = "arn:aws:sqs:us-east-1:123456789012:network-reading-ingest"
  }
}

override_resource {
  target          = aws_sqs_queue.failed
  override_during = plan
  values = {
    arn = "arn:aws:sqs:us-east-1:123456789012:network-reading-ingest-failed"
  }
}

override_resource {
  target          = aws_dynamodb_table.readings
  override_during = plan
  values = {
    arn = "arn:aws:dynamodb:us-east-1:123456789012:table/network-reading-ingest"
  }
}

override_resource {
  target          = aws_cloudwatch_log_group.ingest
  override_during = plan
  values = {
    arn = "arn:aws:logs:us-east-1:123456789012:log-group:/aws/lambda/network-reading-ingest"
  }
}

run "retry_only_failed_records" {
  command = plan
  assert {
    condition     = contains(aws_lambda_event_source_mapping.readings.function_response_types, "ReportBatchItemFailures") && !aws_lambda_event_source_mapping.readings.enabled
    error_message = "The source must be disabled by default and support partial responses."
  }
  assert {
    condition     = aws_sqs_queue.readings.visibility_timeout_seconds >= 6 * aws_lambda_function.ingest.timeout
    error_message = "Allow for throttling and retried Lambda invocations."
  }
  assert {
    condition     = aws_dynamodb_table.readings.hash_key == "eventId" && aws_sqs_queue.failed.sqs_managed_sse_enabled && aws_sqs_queue.readings.sqs_managed_sse_enabled
    error_message = "Use the business event ID and encrypt both queues."
  }
}

run "only_the_source_can_redrive" {
  command = plan
  assert {
    condition = (
      jsondecode(aws_sqs_queue.readings.redrive_policy).deadLetterTargetArn == aws_sqs_queue.failed.arn &&
      jsondecode(aws_sqs_queue.readings.redrive_policy).maxReceiveCount == 5 &&
      aws_sqs_queue.failed.message_retention_seconds > aws_sqs_queue.readings.message_retention_seconds
    )
    error_message = "Send failed deliveries to the longer-lived failure queue after five receives."
  }
  assert {
    condition = (
      jsondecode(aws_sqs_queue_redrive_allow_policy.failed.redrive_allow_policy).redrivePermission == "byQueue" &&
      one(jsondecode(aws_sqs_queue_redrive_allow_policy.failed.redrive_allow_policy).sourceQueueArns) == aws_sqs_queue.readings.arn
    )
    error_message = "Only the ingestion queue may use this dead-letter queue."
  }
}

run "least_privilege_writer" {
  command = plan
  assert {
    condition = (
      length(jsondecode(aws_iam_role_policy.ingest.policy).Statement) == 3 &&
      alltrue([for s in jsondecode(aws_iam_role_policy.ingest.policy).Statement :
        contains([aws_sqs_queue.readings.arn, aws_dynamodb_table.readings.arn, "${aws_cloudwatch_log_group.ingest.arn}:*"], s.Resource) &&
        s.Effect == "Allow" && alltrue([for action in s.Action : !strcontains(action, "*")])
      ])
    )
    error_message = "Use named actions and scope each permission to this lab."
  }
  assert {
    condition = one([for s in jsondecode(aws_iam_role_policy.ingest.policy).Statement :
      one(s.Action) if s.Resource == aws_dynamodb_table.readings.arn
    ]) == "dynamodb:PutItem"
    error_message = "The Lambda only needs PutItem on the readings table."
  }
}

run "verify_packaged_code" {
  command = plan
  assert {
    condition = (
      aws_lambda_function.ingest.source_code_hash == filebase64sha256("../build/ingest.zip") &&
      aws_lambda_function.ingest.handler == "handler.handler" &&
      aws_lambda_function.ingest.runtime == "python3.12" &&
      one(aws_lambda_function.ingest.environment).variables["TABLE_NAME"] == aws_dynamodb_table.readings.name
    )
    error_message = "Use the local ZIP and the table configured for this handler."
  }
}

run "reject_unscoped_account" {
  command = plan
  variables {
    target_account_id = "*"
  }
  expect_failures = [var.target_account_id]
}
