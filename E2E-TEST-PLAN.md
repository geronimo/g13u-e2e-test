# E2E Deployment Test Plan

End-to-end test to deploy a real application through the agent platform to AWS App Runner.

## Prerequisites

### 1. AWS IAM Role for ECR Access (one-time setup)

App Runner needs an IAM role to pull images from ECR:

```bash
aws iam create-role \
  --role-name AppRunnerECRAccess \
  --assume-role-policy-document '{
    "Version": "2012-10-17",
    "Statement": [{
      "Effect": "Allow",
      "Principal": {"Service": "build.apprunner.amazonaws.com"},
      "Action": "sts:AssumeRole"
    }]
  }'

aws iam attach-role-policy \
  --role-name AppRunnerECRAccess \
  --policy-arn arn:aws:iam::aws:policy/service-role/AWSAppRunnerServicePolicyForECRAccess
```

### 2. Local AWS Credentials

Your `~/.aws/credentials` or environment variables need these permissions:

- `ecr:*` (create repo, get auth token, push images)
- `apprunner:*` (create/describe/delete services)
- `iam:PassRole` (pass the ECR access role to App Runner)

### 3. Docker Daemon

Docker must be running locally:

```bash
docker info  # should succeed
```

### 4. Test App on GitHub

Push the test app in this directory to a new public GitHub repo:

```bash
cd e2e-test-app
git init && git add . && git commit -m "init"
gh repo create g13u-e2e-test --public --source=. --push
```

The test app is a zero-dependency Python HTTP server on port 8080 that returns JSON at `/` and `/health`.

## Test Steps

### Step 1: Configure access_role_arn

Set via environment variable (preferred) or edit `backend/config/config.yaml`:

```bash
# Option A: env var
export AGENT_PLATFORM_CLOUD__ACCESS_ROLE_ARN="arn:aws:iam::<ACCOUNT_ID>:role/AppRunnerECRAccess"

# Option B: config.yaml
# Add under cloud:
#   access_role_arn: "arn:aws:iam::<ACCOUNT_ID>:role/AppRunnerECRAccess"
```

### Step 2: Start the API server

```bash
cd backend && uv run uvicorn agent_platform.api.main:create_app --factory --port 8000
```

**Expected:** Server starts, logs show platform initialization, DeployAgent registered.

### Step 3: Trigger deployment

```bash
curl -s -X POST http://localhost:8000/api/v1/deploy \
  -H "Content-Type: application/json" \
  -d '{"github_url": "https://github.com/<YOUR_USER>/g13u-e2e-test"}' | jq .
```

**Expected response (201):**
```json
{
  "job_id": "<uuid>",
  "status": "pending",
  "message": "Deployment initiated"
}
```

Save the `job_id` for polling.

### Step 4: Poll deployment status

```bash
# Poll every 30 seconds until status is "completed" or "failed"
curl -s http://localhost:8000/api/v1/deployments/<JOB_ID> | jq .
```

**Expected progression:**
1. `"status": "pending"` — job queued
2. `"status": "running"` — pipeline executing (clone, build, push, deploy, poll)
3. `"status": "completed"` — App Runner service is live

**Expected final response:**
```json
{
  "job_id": "<uuid>",
  "status": "completed",
  "github_url": "https://github.com/<YOUR_USER>/g13u-e2e-test",
  "result": {
    "status": "success",
    "service_url": "https://<id>.us-east-1.awsapprunner.com",
    "deployment_id": "arn:aws:apprunner:us-east-1:<ACCOUNT>:service/...",
    "image_uri": "<ACCOUNT>.dkr.ecr.us-east-1.amazonaws.com/<YOUR_USER>-g13u-e2e-test:latest",
    "duration_seconds": 120.5
  }
}
```

### Step 5: Verify deployed app

```bash
curl -s https://<service_url_from_step_4>/health | jq .
```

**Expected:**
```json
{
  "status": "healthy",
  "app": "g13u-e2e-test",
  "timestamp": "2026-02-14T..."
}
```

### Step 6: Cleanup (avoid charges)

Delete the App Runner service and ECR repo:

```bash
# Delete App Runner service
aws apprunner delete-service --service-arn "<deployment_id_from_step_4>"

# Delete ECR repository
aws ecr delete-repository --repository-name "<YOUR_USER>-g13u-e2e-test" --force
```

## Pipeline Stages (what happens internally)

| Stage | Service | What happens |
|-------|---------|-------------|
| Clone | GitCloner | `git clone --depth 1` into temp directory |
| Detect | DeployAgent | Checks for `Dockerfile` in repo root |
| Build | ImageBuilder | `docker build` with Docker SDK |
| Push | ImageBuilder | ECR auth, auto-create repo if needed, `docker push` |
| Deploy | DeploymentManager | App Runner `create_service` via boto3 |
| Poll | DeploymentManager | Exponential backoff (2s-60s) until RUNNING or FAILED, max 10 min |
| Report | DeployAgent | Returns DeploymentReport with status, URL, duration |

## Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| Server fails on startup | DeployAgent not registered | Check logs for import errors |
| `access_role_arn required` | Cloud settings not wired | Set `AGENT_PLATFORM_CLOUD__ACCESS_ROLE_ARN` env var |
| ECR push fails | Missing AWS credentials | Run `aws sts get-caller-identity` to verify |
| App Runner CREATE_FAILED | Bad Dockerfile or IAM role | Check App Runner console for detailed error |
| Timeout after 10 min | App Runner slow or stuck | Check App Runner console; increase `max_wait_seconds` |
| Docker build fails | Docker daemon not running | Run `docker info` to verify |
