"""
Unit tests for the URL shortener Lambda handler.
Run with: pytest tests/
Uses moto to mock DynamoDB so no real AWS resources are touched.
"""

import json
import os

import boto3
import pytest
from moto import mock_aws

os.environ["TABLE_NAME"] = "UrlShortenerTable"


@pytest.fixture
def dynamodb_table():
    with mock_aws():
        client = boto3.resource("dynamodb", region_name="us-east-1")
        table = client.create_table(
            TableName="UrlShortenerTable",
            KeySchema=[{"AttributeName": "short_code", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "short_code", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        table.wait_until_exists()
        yield table


def _post_event(url: str) -> dict:
    return {
        "httpMethod": "POST",
        "resource": "/shorten",
        "headers": {"Host": "abc123.execute-api.eu-west-1.amazonaws.com"},
        "requestContext": {"stage": "prod"},
        "body": json.dumps({"url": url}),
    }


def _get_event(short_code: str) -> dict:
    return {
        "httpMethod": "GET",
        "resource": "/{short_code}",
        "pathParameters": {"short_code": short_code},
    }


def test_shorten_url_success(dynamodb_table):
    from src.app import lambda_handler

    response = lambda_handler(_post_event("https://example.com/some/long/path"), None)
    body = json.loads(response["body"])

    assert response["statusCode"] == 201
    assert len(body["short_code"]) == 6
    assert body["long_url"] == "https://example.com/some/long/path"
    assert body["short_code"] in body["short_url"]


def test_shorten_url_rejects_missing_url(dynamodb_table):
    from src.app import lambda_handler

    response = lambda_handler(_post_event(""), None)
    assert response["statusCode"] == 400


def test_shorten_url_rejects_invalid_scheme(dynamodb_table):
    from src.app import lambda_handler

    event = _post_event("ftp://example.com/file")
    response = lambda_handler(event, None)
    assert response["statusCode"] == 400


def test_redirect_success(dynamodb_table):
    from src.app import lambda_handler

    create_resp = lambda_handler(_post_event("https://example.com/target"), None)
    short_code = json.loads(create_resp["body"])["short_code"]

    redirect_resp = lambda_handler(_get_event(short_code), None)

    assert redirect_resp["statusCode"] == 302
    assert redirect_resp["headers"]["Location"] == "https://example.com/target"


def test_redirect_not_found(dynamodb_table):
    from src.app import lambda_handler

    response = lambda_handler(_get_event("doesnt"), None)
    assert response["statusCode"] == 404


def test_click_count_increments(dynamodb_table):
    from src.app import lambda_handler

    create_resp = lambda_handler(_post_event("https://example.com/counted"), None)
    short_code = json.loads(create_resp["body"])["short_code"]

    lambda_handler(_get_event(short_code), None)
    lambda_handler(_get_event(short_code), None)

    item = dynamodb_table.get_item(Key={"short_code": short_code})["Item"]
    assert item["click_count"] == 2
