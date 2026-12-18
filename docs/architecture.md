# Architecture

![Architecture](architecture.svg)

## Responsibilities

| Component | Owns |
|---|---|
| Git (`main`) | Desired state, change history, approvals |
| Argo CD | Detecting drift and applying manifests (`selfHeal` reverts manual `kubectl edit`) |
| Argo Rollouts | Progressive delivery: ReplicaSet scaling, traffic weights, abort |
| Notifications controller | Turning Argo events into webhooks |
| Audit receiver | Append-only operational feed (in-memory in this demo; point to a durable store in production) |

## Why a Rollout instead of a Deployment

A `Deployment` rolling update has no pause points and no automated abort based on health. A `Rollout` expresses `20% -> pause -> 50% -> pause -> 100%` and halts if the new ReplicaSet never becomes available, leaving the stable one serving.

## Failure scenarios and outcomes

| Scenario | Outcome |
|---|---|
| Bad image tag | New pods `ImagePullBackOff`; rollout stuck at step 0 and never shifts traffic; stable pods unaffected |
| Manual change in cluster | `selfHeal` reverts it within the reconciliation interval |
| Manifest deleted from Git | `prune` removes it from the cluster (intended) |
| Argo CD down | Workloads keep running; no new deploys until it returns |

## Production hardening not in this demo

- Traffic routing via an ingress/service mesh (the demo does replica-ratio canary).
- `AnalysisTemplate` with Prometheus metrics for automated promotion/abort.
- Argo CD SSO + RBAC, `AppProject` with source repo and destination restrictions.
- Signed commits and branch protection on `main`.
