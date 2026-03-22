Here's a complete step-by-step guide:

---

## 1. Local Dev — First Time Setup

```bash
# Install uv if you haven't already
curl -LsSf https://astral.sh/uv/install.sh | sh

# Sync dependencies (creates .venv and installs everything from uv.lock)
uv sync
```

That's it. `uv sync` reads `pyproject.toml` + `uv.lock` and creates the `.venv` automatically.

---

## 2. Run Locally on a Specific Port

FastAPI needs an ASGI server. Add `uvicorn` to your dependencies first:

**`pyproject.toml`**
```toml
[project]
name = "new-tuto"
version = "0.1.0"
description = "Add your description here"
readme = "README.md"
requires-python = ">=3.12"
dependencies = [
  "fastapi==0.115.12",
  "uvicorn[standard]==0.34.0"
]
```

Then:
```bash
uv sync  # pick up the new dependency

# Run on port 8080 (or any port you want)
uv run uvicorn main:app --host 0.0.0.0 --port 8080 --reload
```

- `--reload` enables hot-reload on file changes (dev only)
- `--host 0.0.0.0` makes it reachable on your local network, not just `localhost`
- Visit: http://localhost:8080

---

## 3. Containerize the Application

Two important principles:
- **Mirror your local setup** — use `uv` inside Docker too, don't switch to `pip`
- **Keep the image lean** — use multi-stage build

**`Dockerfile`**
```dockerfile
# ---- Base image ----
FROM python:3.12-slim AS base

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# Copy dependency files first (better layer caching)
COPY pyproject.toml uv.lock ./

# Sync dependencies into a fixed location, no .venv needed
RUN uv sync --frozen --no-dev

# Copy application code
COPY main.py .

# ---- Runtime ----
FROM python:3.12-slim AS runtime

WORKDIR /app

# Copy uv binary and installed packages from base
COPY --from=base /usr/local/bin/uv /usr/local/bin/uv
COPY --from=base /app /app

EXPOSE 8080

CMD ["uv", "run", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
```

**`.dockerignore`**
```
.venv
.git
__pycache__
*.pyc
.python-version
README.md
```

**Build and run locally:**
```bash
docker build --no-cache -t new-tuto .

# Run on port 8080, mirroring local dev
docker run -p 8080:8080 new-tuto

# Visit: http://localhost:8080
```

The app inside Docker behaves identically to local dev — same Python version, same locked dependencies via `uv.lock`, same uvicorn server, same port.

---

## 4. Deploy to Google Cloud Run

Cloud Run is the best fit for a FastAPI app — it's serverless, scales to zero, and handles HTTPS automatically.

### Step 1 — Prerequisites

```bash
# Install gcloud CLI if needed, then:
gcloud auth login
gcloud config set project YOUR_PROJECT_ID
```

### Step 2 — Enable required APIs

```bash
gcloud services enable run.googleapis.com artifactregistry.googleapis.com
```

### Step 3 — Create an Artifact Registry repo

```bash
gcloud artifacts repositories create new-tuto \
  --repository-format=docker \
  --location=europe-west1 \  # pick your region
  --description="FastAPI app"
```

### Step 4 — Build and push the image

```bash
# Configure docker auth for Artifact Registry
gcloud auth configure-docker europe-west1-docker.pkg.dev

# Build for linux/amd64 (Cloud Run requirement, even on Apple Silicon)
docker build --platform linux/amd64 -t \
  europe-west1-docker.pkg.dev/YOUR_PROJECT_ID/new-tuto/app:latest .

docker push europe-west1-docker.pkg.dev/YOUR_PROJECT_ID/new-tuto/app:latest
```

### Step 5 — Deploy to Cloud Run

```bash
gcloud run deploy new-tuto \
  --image europe-west1-docker.pkg.dev/YOUR_PROJECT_ID/new-tuto/app:latest \
  --platform managed \
  --region europe-west1 \
  --port 8080 \
  --allow-unauthenticated \  # remove this if you want auth
  --memory 512Mi \
  --cpu 1 \
  --min-instances 0 \
  --max-instances 10
```

Cloud Run will give you a public HTTPS URL like:
`https://new-tuto-xxxxxxxx-ew.a.run.app`

### Step 6 (Optional) — Automate with Cloud Build

Create a `cloudbuild.yaml` for CI/CD on every git push:

```yaml
steps:
  - name: 'gcr.io/cloud-builders/docker'
    args:
      - build
      - --platform=linux/amd64
      - -t
      - europe-west1-docker.pkg.dev/$PROJECT_ID/new-tuto/app:$COMMIT_SHA
      - .

  - name: 'gcr.io/cloud-builders/docker'
    args:
      - push
      - europe-west1-docker.pkg.dev/$PROJECT_ID/new-tuto/app:$COMMIT_SHA

  - name: 'gcr.io/google.com/cloudsdktool/cloud-sdk'
    args:
      - gcloud
      - run
      - deploy
      - new-tuto
      - --image=europe-west1-docker.pkg.dev/$PROJECT_ID/new-tuto/app:$COMMIT_SHA
      - --region=europe-west1
      - --platform=managed

images:
  - europe-west1-docker.pkg.dev/$PROJECT_ID/new-tuto/app:$COMMIT_SHA
```

---

## Summary

| Stage | Command |
|---|---|
| First setup | `uv sync` |
| Local dev | `uv run uvicorn main:app --host 0.0.0.0 --port 8080 --reload` |
| Docker build | `docker build --platform linux/amd64 -t new-tuto .` |
| Docker run | `docker run -p 8080:8080 new-tuto` |
| Deploy | `gcloud run deploy new-tuto --image ... --port 8080` |

The key consistency guarantee: **`uv.lock` is committed to git**, so `uv sync --frozen` inside Docker installs the exact same dependency tree as your local machine — no surprises in production.