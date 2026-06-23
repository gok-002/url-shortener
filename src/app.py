"""
Serverless URL Shortener
-------------------------
AWS Lambda handler that powers a tiny URL-shortening service.

Endpoints (via API Gateway):
    POST /shorten   { "url": "https://example.com/very/long/path" }
                     -> { "short_code": "aZ3kP9", "short_url": ".../aZ3kP9" }

    GET  /{short_code}
                     -> 302 redirect to the original URL

Storage: DynamoDB table with a single primary key `short_code`.
"""

import json
import os
import random
import string
import time

import boto3
from botocore.exceptions import ClientError

dynamodb = boto3.resource("dynamodb")
TABLE_NAME = os.environ.get("TABLE_NAME", "UrlShortenerTable")
table = dynamodb.Table(TABLE_NAME)

CODE_LENGTH = 6
CODE_ALPHABET = string.ascii_letters + string.digits


def _generate_code(length: int = CODE_LENGTH) -> str:
    """Generate a random alphanumeric short code."""
    return "".join(random.choices(CODE_ALPHABET, k=length))


def _response(status_code: int, body: dict, extra_headers: dict | None = None) -> dict:
    headers = {"Content-Type": "application/json"}
    if extra_headers:
        headers.update(extra_headers)
    return {
        "statusCode": status_code,
        "headers": headers,
        "body": json.dumps(body),
    }


def shorten_url(event: dict) -> dict:
    """Handle POST /shorten — create a new short code for a long URL."""
    try:
        payload = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return _response(400, {"error": "Invalid JSON body"})

    long_url = payload.get("url")
    if not long_url or not isinstance(long_url, str):
        return _response(400, {"error": "Field 'url' is required and must be a string"})

    if not (long_url.startswith("http://") or long_url.startswith("https://")):
        return _response(400, {"error": "URL must start with http:// or https://"})

    # Try a handful of times in case of a rare code collision.
    for _ in range(5):
        short_code = _generate_code()
        try:
            table.put_item(
                Item={
                    "short_code": short_code,
                    "long_url": long_url,
                    "created_at": int(time.time()),
                    "click_count": 0,
                },
                ConditionExpression="attribute_not_exists(short_code)",
            )
            break
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                continue  # collision, try another code
            raise
    else:
        return _response(500, {"error": "Could not generate a unique short code, try again"})

    domain = event.get("headers", {}).get("Host", "your-api-id.execute-api.region.amazonaws.com")
    stage = event.get("requestContext", {}).get("stage", "")
    base = f"https://{domain}/{stage}".rstrip("/")

    return _response(
        201,
        {
            "short_code": short_code,
            "short_url": f"{base}/{short_code}",
            "long_url": long_url,
        },
    )


def redirect(event: dict) -> dict:
    """Handle GET /{short_code} — look up the long URL and redirect."""
    short_code = event.get("pathParameters", {}).get("short_code")
    if not short_code:
        return _response(400, {"error": "Missing short_code in path"})

    result = table.get_item(Key={"short_code": short_code})
    item = result.get("Item")

    if not item:
        return _response(404, {"error": "Short URL not found"})

    # Best-effort click counter (not atomic on purpose, keeps the demo simple).
    try:
        table.update_item(
            Key={"short_code": short_code},
            UpdateExpression="SET click_count = click_count + :inc",
            ExpressionAttributeValues={":inc": 1},
        )
    except ClientError:
        pass  # don't fail the redirect just because the counter update failed

    return {
        "statusCode": 302,
        "headers": {"Location": item["long_url"]},
        "body": "",
    }


def lambda_handler(event: dict, context) -> dict:
    """Single entry point routed by HTTP method + path, per API Gateway proxy integration."""
    route_key = event.get("routeKey") or f'{event.get("httpMethod")} {event.get("resource")}'

    if event.get("httpMethod") == "POST" and event.get("resource") == "/shorten":
        return shorten_url(event)

    if event.get("httpMethod") == "GET" and event.get("resource") == "/{short_code}":
        return redirect(event)

    return _response(404, {"error": f"No handler for route: {route_key}"})
