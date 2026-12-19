# Autonomous GitOps & Canary Auto-Rollback

> **New here? Start with the [step-by-step guide](docs/STEP-BY-STEP.md)** and the **[hands-on walkthrough](docs/WALKTHROUGH.md).** The guide walks through prerequisites, setup, building each component, deploying, verifying, troubleshooting and adapting the project to your own.

GitOps delivery for the `payment-api` service. Git is the only way to change what runs in the `production` namespace: **Argo CD** reconciles the cluster to `main`, **Argo Rollouts** performs the canary, and a small **audit receiver** records every sync and rollback event so there is a durable answer to "who changed what, when".

![Architecture](docs/architecture.svg)

## Flow

1. An engineer opens a PR changing `apps/payment-api/rollout.yaml` (image tag, env, replicas).
2. CI validates the manifests (`kubeconform`, `kube-linter`). A reviewer approves, the PR merges to `main`.
3. Argo CD (automated sync, `prune`, `selfHeal`) applies the change.
4. Argo Rollouts shifts traffic in steps (20 % -> 50 % -> 100 %) with pauses. If a step fails, the rollout aborts and the stable ReplicaSet keeps serving.
5. The notifications controller posts `sync-succeeded`, `sync-failed` and `rollout-aborted` events to the audit receiver.
6. To roll back, **revert the commit**. Argo CD syncs the revert; no `kubectl` in production.

## Repository layout

```
apps/payment-api/        Rollout + Service (what Argo CD syncs)
argocd/                  Application + notifications config
audit-receiver/          FastAPI webhook sink with tests and Dockerfile
scripts/bootstrap.sh     local kind cluster with Argo CD and Argo Rollouts
docs/                    architecture, runbook, console captures
```

## Run it locally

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

## Day-two operations

| Task | How |
|---|---|
| Release | PR to `main` changing the image tag |
| Roll back | `git revert <sha>` and push; Argo CD reconciles |
| Pause automation | Remove `syncPolicy.automated` in `argocd/application.yaml` |
| Force a refresh | `kubectl -n argocd annotate app cloudscale-payment-api argocd.argoproj.io/refresh=hard --overwrite` |
| Who changed production? | `git log apps/payment-api` + the audit receiver feed |

## Verified behaviour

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
