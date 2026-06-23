# Serverless URL Shortener

A tiny, production-style URL shortening service built entirely on AWS managed
services — no servers to patch, no idle cost when nobody's using it.

```
                 ┌──────────────────┐
   POST /shorten │                  │
  ──────────────▶│   API Gateway    │
                 │  (REST API)      │
   GET /{code}   │                  │
  ──────────────▶│                  │
                 └────────┬─────────┘
                          │ invokes
                          ▼
                 ┌──────────────────┐
                 │   AWS Lambda      │
                 │  (Python 3.12)    │
                 │  app.lambda_handler│
                 └────────┬─────────┘
                          │ get/put/update item
                          ▼
                 ┌──────────────────┐
                 │    DynamoDB       │
                 │ UrlShortenerTable │
                 │  PK: short_code   │
                 └──────────────────┘
```

## Why this project

I built this to get hands-on with the serverless pattern that comes up
constantly in backend/cloud roles: **API Gateway → Lambda → DynamoDB**.
It's intentionally small so the architecture stays easy to read end-to-end,
while still covering things that show up in real systems:

- Idempotent-ish code generation with collision retries (`ConditionExpression`)
- Proper HTTP status codes (`201`, `302`, `400`, `404`, `500`)
- A non-blocking analytics counter (click count) that won't break the
  redirect if it fails
- Full unit test coverage using **moto** to mock AWS — no real account
  needed to run the test suite
- Infrastructure as Code with AWS SAM (one command to deploy)

## How it works

| Endpoint | Method | Description |
|---|---|---|
| `/shorten` | `POST` | Body `{"url": "https://..."}` → returns a 6-character short code |
| `/{short_code}` | `GET` | 302-redirects to the original long URL, increments click count |

Example:

```bash
curl -X POST https://<api-id>.execute-api.<region>.amazonaws.com/Prod/shorten \
  -H "Content-Type: application/json" \
  -d '{"url": "https://github.com/your-username/very/long/repo/path"}'

# {"short_code": "aZ3kP9", "short_url": "https://.../Prod/aZ3kP9", "long_url": "https://github.com/..."}

curl -i https://<api-id>.execute-api.<region>.amazonaws.com/Prod/aZ3kP9
# HTTP/1.1 302 Found
# Location: https://github.com/your-username/very/long/repo/path
```

## Tech stack

- **AWS Lambda** — request handling logic (Python 3.12)
- **Amazon API Gateway** — REST API, routes requests to Lambda
- **Amazon DynamoDB** — single-table store, on-demand billing
- **AWS SAM** — Infrastructure as Code + local build/deploy tooling
- **moto / pytest** — fully mocked unit tests

## Project structure

```
url-shortener/
├── src/
│   ├── app.py              # Lambda handler (shorten + redirect logic)
│   └── requirements.txt    # runtime dependencies (boto3)
├── tests/
│   └── test_app.py         # unit tests (moto-mocked DynamoDB)
├── conftest.py              # dummy AWS credentials for safe local testing
├── template.yaml            # AWS SAM template (API Gateway + Lambda + DynamoDB)
└── requirements-dev.txt     # test dependencies
```

## Running the tests locally

No AWS account required — everything is mocked.

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements-dev.txt
pytest tests/ -v
```

## Deploying (optional)

Requires the [AWS SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html)
and an AWS account with configured credentials.

```bash
sam build
sam deploy --guided
```

This provisions the DynamoDB table, the Lambda function, and the API Gateway
REST API, and prints the live `ApiUrl` you can curl.

## Possible next steps

- Custom short codes (`POST /shorten` with an optional `alias` field)
- TTL-based link expiry using DynamoDB's native TTL attribute
- A CloudWatch dashboard for click metrics
- Rate limiting via API Gateway usage plans

## Cost note

Both Lambda and DynamoDB (on-demand mode) are pay-per-use. At hobby-project
traffic levels this runs comfortably within the AWS Free Tier.
