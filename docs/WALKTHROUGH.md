# Hands-on walkthrough: GitOps delivery with Argo CD and canary releases

In GitOps, **Git is the only way to change production**. You will build a local cluster where a commit to `main` is automatically applied by Argo CD, rolled out gradually by Argo Rollouts (20 % then 50 % then 100 % of traffic), reported to an audit service, and rolled back by reverting the commit. You will also ship a *broken* release on purpose and watch the old version keep serving.

Time: about 90 minutes. You need Docker Desktop, `kind`, `kubectl`, Git, Python 3.11+, and a GitHub repository you own (fork this one) because Argo CD pulls from a Git URL.

---

## The loop you are building

```
engineer -> PR changes apps/payment-api/rollout.yaml -> CI lint -> review -> merge to main
main -> Argo CD (watches Git) -> applies to cluster -> Argo Rollouts shifts traffic in steps
events (sync ok, sync failed, rollout aborted) -> notifications -> audit receiver
rollback = git revert -> Argo CD syncs the revert
```

Nobody runs `kubectl apply` against production. The cluster *converges to Git*. If someone changes the cluster by hand, `selfHeal` puts it back to what Git says, so Git is also your audit trail.

---

## Step 1. Fork, clone and install the tools

```powershell
git clone https://github.com/<you>/Autonomous-GitOps-Canary-Auto-Rollback.git
cd Autonomous-GitOps-Canary-Auto-Rollback
```

Install `kind` and `kubectl` (see the prerequisites in `docs/STEP-BY-STEP.md`). Optionally install the Argo Rollouts kubectl plugin for a live view (`kubectl argo rollouts ...`).

---

## Step 2. Understand the application manifests (`apps/`)

`apps/payment-api/rollout.yaml` is an Argo Rollouts **`Rollout`**, a drop-in replacement for a `Deployment` with release strategy built in:

```yaml
strategy:
  canary:
    maxSurge: 1
    maxUnavailable: 0
    steps:
      - setWeight: 20
      - pause: { duration: 30s }
      - setWeight: 50
      - pause: { duration: 30s }
```

Read it as: *start one new pod beside the old ones (`maxSurge: 1`), never remove an old pod before a new one is ready (`maxUnavailable: 0`); send 20 % of the replicas to the new version, wait 30 seconds, go to 50 %, wait 30 seconds, then finish at 100 %.* Other details: 2 replicas, `revisionHistoryLimit: 3`, a readiness probe on `/` every 5 seconds, resource requests and limits, `allowPrivilegeEscalation: false`.

> Honest note on what this example does *not* do: the pauses are fixed timers, with no automatic metric analysis (`AnalysisTemplate`). "Auto-rollback" here comes from the Rollout aborting when new pods never become ready (the readiness probe fails), and from you reverting in Git. To make the rollout decide by itself using error rate or latency, add an `AnalysisTemplate` that queries Prometheus and reference it in the steps. Also, the example pod has `runAsNonRoot: false` and a writable root filesystem for simplicity (it is stock nginx); a production service should set `runAsNonRoot: true` and `readOnlyRootFilesystem: true`.

`apps/payment-api/service.yaml` exposes the pods; `apps/namespace.yaml` creates the `production` namespace.

---

## Step 3. Understand the Argo CD Application (`argocd/application.yaml`)

| Field | Meaning |
|---|---|
| `source.repoURL: REPO_URL` | Placeholder the bootstrap script replaces with **your** repository URL |
| `source.path: apps/payment-api` and `targetRevision: main` | Watch this folder on this branch |
| `destination.namespace: production` | Deploy there |
| `syncPolicy.automated.prune: true` | Delete cluster objects that are removed from Git |
| `syncPolicy.automated.selfHeal: true` | Undo manual changes in the cluster |
| `CreateNamespace=true` | Create the namespace if missing |

`argocd/notifications-cm.yaml` configures Argo CD notifications: a webhook service called `audit` pointing at `http://host.docker.internal:8000/webhook/gitops-events` (your laptop from inside kind), JSON templates for `sync-succeeded` and `sync-failed`, and triggers that fire when the sync operation phase is `Succeeded` or `Error`/`Failed`.

---

## Step 4. Run the audit receiver and its tests

The receiver is a tiny FastAPI service that records events.

```powershell
cd audit-receiver
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest -q
uvicorn gitops_audit_receiver:app --port 8000
```

In another terminal:

```powershell
curl http://localhost:8000/
curl -X POST http://localhost:8000/webhook/gitops-events -H "Content-Type: application/json" -d "{\"app\":\"payment-api\",\"event_type\":\"SYNC_SUCCEEDED\",\"revision\":\"abc123\"}"
curl http://localhost:8000/
```

The first call shows `total_events_logged: 0`; the POST returns HTTP **202** with `{"accepted": true, "id": 1}`; the third call lists the event with a UTC timestamp. Read `gitops_audit_receiver.py` for the design choices: pydantic `max_length` limits on every field (a webhook endpoint must never accept unbounded input), a bounded in-memory history (`deque(maxlen=1000)`), and a `/healthz` endpoint. In production persist events (a database or log pipeline) instead of memory.

Leave the receiver running; the cluster will send events to it.

---

## Step 5. Bootstrap the cluster

Push your fork first (`git push`), because Argo CD reads from GitHub. Then, from the repository root, in Git Bash or WSL (the script is bash):

```bash
./scripts/bootstrap.sh https://github.com/<you>/Autonomous-GitOps-Canary-Auto-Rollback.git
```

What `scripts/bootstrap.sh` does, in order:

1. Checks that `kind` and `kubectl` exist.
2. Creates a kind cluster named `cloudscale-gitops` if it does not exist and switches `kubectl` to it; waits for the node to be Ready.
3. Installs **Argo CD** (server-side apply, because its CRDs are large) into namespace `argocd`.
4. Installs **Argo Rollouts** into `argo-rollouts`.
5. Waits for the Argo CD server and repo server deployments.
6. Applies the `production` namespace and the notifications ConfigMap.
7. Applies `argocd/application.yaml` with `REPO_URL` replaced by your URL.

Then watch it converge:

```bash
kubectl -n argocd get applications
kubectl -n production get rollout,pods
```

(The repository must be public for this simple setup; for a private one add repository credentials to Argo CD.) Open the Argo CD UI with `kubectl -n argocd port-forward svc/argocd-server 8443:443` and the initial admin password from `kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath="{.data.password}"` (base64-decode it).

---

## Step 6. Release a new version with a canary

1. Edit `apps/payment-api/rollout.yaml`: change `image: nginx:1.26-alpine` to `nginx:1.27-alpine`.
2. Commit and push to `main`.
3. Watch:

   ```bash
   kubectl argo rollouts get rollout payment-api -n production --watch
   ```

   You should see the new ReplicaSet scale up, the rollout paused at **20 %** for 30 s, then **50 %**, then fully promoted, with the old ReplicaSet scaled down at the end. Argo CD syncs within a few minutes by default (or refresh it with the annotation in the table below).

---

## Step 7. Ship a bad release and watch the stable version survive

1. Change the image to a tag that does not exist, for example `nginx:9.99-alpine`. Commit and push.
2. Observe:

   ```bash
   kubectl -n production get pods
   ```

   The new pod goes to `ErrImagePull` / `ImagePullBackOff` and never becomes ready, so the rollout never advances past the first step and the **stable pods keep serving every request**. There was no outage.
3. **Roll back by reverting Git**, not by touching the cluster:

   ```bash
   git revert HEAD
   git push
   ```

   Argo CD syncs the revert; the Rollout returns to the good version. The audit receiver shows the events.

---

## Step 8. Day-two operations (memorise this table)

| Task | How |
|---|---|
| Release | PR to `main` changing the image tag |
| Roll back | `git revert <sha>` and push; Argo CD reconciles |
| Pause automation | Remove `syncPolicy.automated` in `argocd/application.yaml` |
| Force a refresh | `kubectl -n argocd annotate app cloudscale-payment-api argocd.argoproj.io/refresh=hard --overwrite` |
| Who changed production? | `git log apps/payment-api` plus the audit receiver feed |

## Step 9. The CI checks

`.github/workflows/ci.yml` validates the manifests before they can merge: schema validation with kubeconform and `kube-linter` using `.kube-linter.yaml`, which enables only four checks (unset CPU requirements, unset memory requirements, `latest` tag, privilege escalation). Extend that list as your standards grow; each check you enable becomes a rule nobody can forget.

## Step 10. Tear down

```bash
kind delete cluster --name cloudscale-gitops
```

(Or `make down`.)

## Make it your own

- Add an `AnalysisTemplate` and use `analysis` steps so the rollout aborts automatically on error rate.
- Split into environments with Kustomize overlays and one Argo CD `Application` per environment, promoting by changing the image tag in each environment's overlay through pull requests.
- Add an `ApplicationSet` to manage many services.
- Replace the in-memory audit receiver with a durable store.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Application stays `Unknown` or `ComparisonError` | Argo CD cannot read your repository URL or path | Check the URL, that the repo is public (or credentials added), and `path: apps/payment-api` |
| Pods never created | Rollouts CRDs missing | Confirm the `argo-rollouts` install step succeeded |
| No events at the receiver | `host.docker.internal` not resolvable from kind on your OS | Use your host IP in `notifications-cm.yaml` |
| Sync does not trigger | Polling interval | Annotate the app for a hard refresh (table above) |
