# Autonomous GitOps & Canary Auto-Rollback: step-by-step guide

> Follow this document from top to bottom and you will have the whole project running on your own machine, understand every moving part, and know exactly what to change to build your own version. Commands are given for **Windows PowerShell** and for **macOS / Linux (bash)** wherever they differ.

## Contents

1. [What you are building](#what-you-are-building)
2. [Prerequisites](#prerequisites)
3. [Get the code](#get-the-code)
4. [Project map: what every file is for](#project-map-what-every-file-is-for)
5. [Set up your local environment](#set-up-your-local-environment)
6. [Build and understand it, step by step](#build-and-understand-it-step-by-step)
7. [Verify it works](#verify-it-works)
8. [How the CI pipeline protects you](#how-the-ci-pipeline-protects-you)
9. [Make it your own](#make-it-your-own)
10. [Troubleshooting](#troubleshooting)
11. [Clean up](#clean-up)
12. [Further reading](#further-reading)

## What you are building

GitOps delivery for the `payment-api` service. Git is the only way to change what runs in the `production` namespace: **Argo CD** reconciles the cluster to `main`, **Argo Rollouts** performs the canary, and a small **audit receiver** records every sync and rollback event so there is a durable answer to "who changed what, when".

![Architecture](architecture.svg)

*Figure 1: the architecture you will assemble. The same diagram, with a written walkthrough of every box and arrow, is in [architecture.md](architecture.md).*

| | |
|---|---|
| Difficulty | Intermediate |
| Time to reproduce | 1 to 2 hours |
| What you need | Git, Python 3.11+, Docker Desktop (with Compose v2), kubectl, kind (local Kubernetes), GNU Make (optional) |
| Cloud cost | Nothing. Everything runs locally. |

**How much has been verified.** The unit tests pass (4 tests on the last run). Anything not listed here is a design described in the documentation rather than something measured.

## Prerequisites

Install each tool below, then run its check command. Every check should print a version number rather than an error.

| Tool | Windows (PowerShell) | macOS (Homebrew) | Check |
|---|---|---|---|
| Git | `winget install --id Git.Git -e` | `brew install git` | `git --version` |
| Python 3.12+ | `winget install --id Python.Python.3.12 -e` | `brew install python@3.12` | `python --version` |
| Docker Desktop (with Compose v2) | `winget install --id Docker.DockerDesktop -e` | `brew install --cask docker` | `docker compose version` |
| kubectl | `winget install --id Kubernetes.kubectl -e` | `brew install kubectl` | `kubectl version --client` |
| kind (local Kubernetes) | `winget install --id Kubernetes.kind -e` | `brew install kind` | `kind version` |
| GNU Make (optional) | `winget install --id GnuWin32.Make -e` | `xcode-select --install` | `make --version` |

On Linux use your package manager (`apt`, `dnf`, ...) or the vendor's download page for the same tools.

## Get the code

```bash
git clone https://github.com/Maarioon/Autonomous-GitOps-Canary-Auto-Rollback.git
cd Autonomous-GitOps-Canary-Auto-Rollback
```
Look around before you run anything:

```bash
ls            # macOS / Linux
dir           # Windows
```
## Project map: what every file is for

| Path | What it is |
|---|---|
| `.editorconfig` | Editor formatting rules |
| `.github/workflows/ci.yml` | GitHub Actions pipeline (lint, test, validate on every push and pull request) |
| `.gitignore` | Files Git must never track (virtualenvs, state, secrets) |
| `.kube-linter.yaml` | YAML configuration |
| `LICENSE` | MIT license |
| `Makefile` | Shortcut targets: up, down, receiver, test |
| `README.md` | Project overview |
| `apps/namespace.yaml` | Kubernetes/YAML manifest: Namespace |
| `apps/payment-api/rollout.yaml` | Kubernetes/YAML manifest: Rollout |
| `apps/payment-api/service.yaml` | Kubernetes/YAML manifest: Service |
| `argocd/application.yaml` | Kubernetes/YAML manifest: Application |
| `argocd/notifications-cm.yaml` | Kubernetes/YAML manifest: ConfigMap |
| `audit-receiver/Dockerfile` | Container image build |
| `audit-receiver/gitops_audit_receiver.py` | Webhook sink that records GitOps lifecycle events (sync, canary abort, revert). |
| `audit-receiver/requirements-dev.txt` | Python dependencies |
| `audit-receiver/requirements.txt` | Python dependencies |
| `audit-receiver/test_receiver.py` | Unit tests (4 test functions) |
| `docs/architecture.md` | Documentation |
| `docs/architecture.svg` | Architecture diagram (vector) |
| `docs/runbook.md` | Documentation |
| `scripts/bootstrap.sh` | Shell script: Local GitOps environment: kind + Argo CD + Argo Rollouts, then register the Application. |
| `docs/screenshots/*.png` | 16 screenshots of the working system (account identifiers are blurred) |

## Set up your local environment

**Step 1. Create an isolated Python environment** so this project's packages do not mix with anything else on your machine.

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```
If PowerShell refuses to run the script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and retry.

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```
Your prompt now starts with `(.venv)`. Everything you install from here stays inside this folder.

**Step 2. Install the dependencies.**

```bash
pip install pytest
```
**Step 3. Run the tests.** This is the quickest way to prove your environment is correct.

```bash
python -m pytest -v
```
What you should see: every test line ending in `PASSED`, and a final summary like:

```text
4 passed, 4 warnings in 7.33s
```
## Build and understand it, step by step

This is the heart of the guide. Each step explains **what** you are building, **why** it is designed that way, and shows the real code from this repository so you can copy the approach for your own project.

### Step 1. Webhook sink that records GitOps lifecycle events (sync, canary abort, revert).

**What and why.** Webhook sink that records GitOps lifecycle events (sync, canary abort, revert).

**Files for this step:** `audit-receiver/gitops_audit_receiver.py`

`audit-receiver/gitops_audit_receiver.py` explained: Webhook sink that records GitOps lifecycle events (sync, canary abort, revert).

| Name | Kind | Signature | Notes |
|---|---|---|---|
| `GitOpsEvent` | class | `(BaseModel)` | see source |
| `home` | def | `()` | see source |
| `healthz` | def | `()` | see source |
| `receive` | def | `(event: GitOpsEvent)` | see source |

**Reading guide.** Read the code in this order; each entry says what the function takes, what it decides, what it calls and what it gives back, so you can follow the logic before reading the lines.

- `home` (line 25)
  - **Returns** `{'service': 'CloudScale GitOps Audit Receiver', 'status': 'running', '`
- `healthz` (line 35)
  - **Returns** `{'status': 'ok'}`
- `receive` (line 40)
  - **Takes** `event` (`GitOpsEvent`)
  - **Calls** `post`, `info`, `isoformat`, `model_dump`, `now`
  - **Returns** `{'accepted': True, 'id': total_events}`

<details>
<summary><code>audit-receiver/gitops_audit_receiver.py</code> (46 lines) &mdash; click to read the full file</summary>

```python
"""Webhook sink that records GitOps lifecycle events (sync, canary abort, revert)."""
import logging
from collections import deque
from datetime import datetime, timezone

from fastapi import FastAPI
from pydantic import BaseModel, Field

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
logger = logging.getLogger("GitOpsAuditReceiver")

app = FastAPI(title="CloudScale GitOps Audit Receiver")
audit_history: deque = deque(maxlen=1000)
total_events = 0


class GitOpsEvent(BaseModel):
    app: str = Field(..., max_length=128)
    event_type: str = Field(..., max_length=64)
    revision: str = Field("", max_length=64)
    message: str = Field("", max_length=1000)


@app.get("/")
async def home():
    return {
        "service": "CloudScale GitOps Audit Receiver",
        "status": "running",
        "total_events_logged": total_events,
        "recent_events": list(audit_history)[-10:],
    }


@app.get("/healthz")
async def healthz():
    return {"status": "ok"}


@app.post("/webhook/gitops-events", status_code=202)
async def receive(event: GitOpsEvent):
    global total_events
    record = {"timestamp": datetime.now(timezone.utc).isoformat(), **event.model_dump()}
    audit_history.append(record)
    total_events += 1
    logger.info("%s | %s | rev=%s | %s", event.app, event.event_type, event.revision, event.message)
    return {"accepted": True, "id": total_events}
```

</details>

**Checkpoint 1.** Run `python -m pytest -v` again; the tests that exercise these files must still pass. If a test fails, the failure message names the exact function and the expected value.

### Shortcut commands

The `Makefile` wraps the common commands. Available targets:

```text
up
down
receiver
test
```
Run one with `make <target>`. On Windows without `make`, open the `Makefile` and run the listed commands by hand.

### Commands and notes from the project documentation

These sections come from the project's own README and cover the project-specific commands in the order the author uses them.

**Run it locally**

Prerequisites: Docker, `kind`, `kubectl`, `git`.

```bash
./scripts/bootstrap.sh https://github.com/<your-org>/<this-repo>.git
kubectl -n production get rollout payment-api
kubectl argo rollouts get rollout payment-api -n production --watch   # if the plugin is installed
```

Run the audit receiver:

```bash
cd audit-receiver
pip install -r requirements.txt
uvicorn gitops_audit_receiver:app --port 8000
curl localhost:8000/
```

Tear down: `kind delete cluster --name cloudscale-gitops`.

### Kubernetes manifests

These manifests are applied with `kubectl`. To try them locally, create a throwaway cluster with kind first (`kind create cluster --name demo`), then:

- `apps/namespace.yaml`: Kubernetes/YAML manifest: Namespace
- `apps/payment-api/rollout.yaml`: Kubernetes/YAML manifest: Rollout
- `apps/payment-api/service.yaml`: Kubernetes/YAML manifest: Service
- `argocd/application.yaml`: Kubernetes/YAML manifest: Application
- `argocd/notifications-cm.yaml`: Kubernetes/YAML manifest: ConfigMap

```bash
kubectl apply --dry-run=server -f <file>   # validate against the API first
kubectl apply -f <file>
kubectl get all -A
```
## Verify it works

The tests are the executable specification of the behaviour. Run them all, then one file or one test while you work:

```bash
python -m pytest -v
python -m pytest tests/ -k <word-in-test-name> -v
```
| Test file | Test | What it proves |
|---|---|---|
| `audit-receiver/test_receiver.py` | `test_home_starts_empty` | Home starts empty. |
| `audit-receiver/test_receiver.py` | `test_event_is_recorded` | Event is recorded. |
| `audit-receiver/test_receiver.py` | `test_invalid_payload_rejected` | Invalid payload rejected. |
| `audit-receiver/test_receiver.py` | `test_history_is_bounded` | History is bounded. |

To see that a test genuinely protects behaviour, break the code on purpose (for example change a threshold constant), run the tests, watch the matching test fail with a clear message, then undo the change.

**Further checks suggested by the project:**

The scenarios below were exercised on a local kind cluster; screenshots are in [docs/screenshots](docs/screenshots).

### Cluster and controllers

| | |
|---|---|
| ![Tool versions](docs/screenshots/01-tool-versions.png) | `kubectl` 1.37 client and `kind` 0.24 |
| ![kind create](docs/screenshots/02-kind-create-cluster.png) | Cluster `cloudscale-gitops` created (kindest/node v1.31) |
| ![Nodes](docs/screenshots/03-node-ready.png) | Control plane `Ready` |
| ![Rollouts](docs/screenshots/04-argo-rollouts-install.png) | Argo Rollouts CRDs and controller applied (server-side) |
| ![Argo CD pods](docs/screenshots/05-argocd-pods-running.png) | All Argo CD components and the rollouts controller `Running` |

### Application and reconciliation

| | |
|---|---|
| ![Deployment](docs/screenshots/06-deployment-manifest.png) | First version of the workload manifest (2 replicas, nginx 1.25) |
| ![Commit](docs/screenshots/07-manifest-commit-push.png) | Manifest committed and pushed to `main` |
| ![Application](docs/screenshots/08-argocd-application.png) | Argo CD `Application` with automated sync |
| ![Pods](docs/screenshots/09-payment-api-pods-running.png) | Both replicas `Running` in `production` |

### Canary, bad release, rollback

| | |
|---|---|
| ![Canary release](docs/screenshots/10-canary-release-commit.png) | Canary release: bump nginx to 1.26 |
| ![Receiver code](docs/screenshots/11-audit-receiver-code.png) | Audit receiver implementation |
| ![Receiver output](docs/screenshots/12-audit-receiver-events.png) | Receiver returning logged events |
| ![Broken canary](docs/screenshots/13-broken-canary-commit.png) | Simulated bad image tag pushed to `main` |
| ![ImagePullBackOff](docs/screenshots/14-broken-canary-pods.png) | New pod `ErrImagePull`; the stable pods keep serving, so no outage |
| ![Revert](docs/screenshots/15-git-revert-and-webhook.png) | `git revert`, push, and a `CANARY_ABORTED_AND_REVERTED` event posted to the receiver |
| ![Cleanup](docs/screenshots/16-cleanup.png) | Environment cleaned up with `kind delete cluster` |

## How the CI pipeline protects you

`.github/workflows/ci.yml` runs automatically on every push and pull request on GitHub, so nobody can merge code that breaks the checks. Its steps, in order:

1. **kubeconform**: `|`
2. **kube-linter**: `stackrox/kube-linter-action@v1`

Open the **Actions** tab of your fork to watch it run. A red cross means a step failed; click it to read the log, fix the cause locally with the same command, and push again.

<details>
<summary><code>.github/workflows/ci.yml</code> (38 lines) &mdash; click to read the full file</summary>

```yaml
name: ci

on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read

jobs:
  manifests:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: kubeconform
        run: |
          docker run --rm -v "$PWD:/work" ghcr.io/yannh/kubeconform:latest \
            -strict -summary -ignore-missing-schemas /work/apps
      - name: kube-linter
        uses: stackrox/kube-linter-action@v1
        with:
          directory: apps
          config: .kube-linter.yaml

  receiver:
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: audit-receiver
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install -r requirements-dev.txt
      - run: pytest -q
      - run: docker build -t audit-receiver .
```

</details>

## Make it your own

Follow this checklist to turn the project into your own, not a copy of mine:

1. **Fork or copy.** Click *Fork* on GitHub (or `git clone` then delete `.git` and run `git init`) so history starts clean.
2. **Rename identifiers.** Search for the project's resource and package names and replace them with yours: `git grep -n "<old-name>"`.
3. **Swap the inputs.** Replace sample data and config values with your own sources, keeping the data shapes the tests expect.
4. **Change one behaviour at a time.** Write or edit a test first, watch it fail, change the code until it passes.
5. **Keep the tests green.** They are your safety net when you change thresholds, schemas or rules.
6. **Update the diagram** in `docs/architecture.svg` and the notes in `docs/architecture.md` whenever the design changes, so the documentation stays true.
7. **Never commit secrets or account IDs.** Use environment variables or a secret manager; `.gitignore` already excludes common secret files.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `python` is not recognized | Python not on PATH | Reinstall and tick *Add python.exe to PATH*; or use `py` on Windows |
| `ModuleNotFoundError` when running tests | Virtual environment not active or dependencies not installed | Activate `.venv`, then re-run the install command |
| PowerShell: *running scripts is disabled* | Execution policy | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| `pytest` collects 0 tests | Wrong directory | Run it from the repository root, where `conftest.py` lives |
| `Cannot connect to the Docker daemon` | Docker Desktop not running | Start it and wait for the whale icon to settle |
| Port already allocated | Another program uses the port | Stop it or change the left side of the port mapping |
| Container keeps restarting | Dependency not ready or bad config | `docker compose logs <service>` |
| `kubectl` talks to the wrong cluster | Wrong context | `kubectl config get-contexts` then `kubectl config use-context <name>` |

## Clean up

Leave the Python environment with `deactivate` and delete the `.venv` folder when you no longer need it.

## Further reading

- [Argo CD and Argo Rollouts docs](https://argo-rollouts.readthedocs.io/)
- [pytest documentation](https://docs.pytest.org/)
- [Kubernetes documentation](https://kubernetes.io/docs/home/)
- [GitHub Actions documentation](https://docs.github.com/actions)

- Architecture write-up for this repo: [architecture.md](architecture.md)

