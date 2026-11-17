"""Idempotent DynamoDB Local initialization, executed inside the analytics image."""
import time

import boto3
from botocore.exceptions import ClientError, ConnectionClosedError, EndpointConnectionError

client = boto3.client("dynamodb", endpoint_url="http://dynamodb:8000")
for attempt in range(30):
    try:
        tables = client.list_tables()["TableNames"]
        if "ToggleMasterAnalytics" not in tables:
            client.create_table(
                TableName="ToggleMasterAnalytics",
                KeySchema=[{"AttributeName": "event_id", "KeyType": "HASH"}],
                AttributeDefinitions=[{"AttributeName": "event_id", "AttributeType": "S"}],
                BillingMode="PAY_PER_REQUEST",
            )
        print("ToggleMasterAnalytics pronta.")
        break
    except (EndpointConnectionError, ConnectionClosedError):
        if attempt == 29:
            raise
        time.sleep(2)
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ResourceInUseException":
            raise
        print("ToggleMasterAnalytics já está sendo inicializada.")
        break
