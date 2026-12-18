#!/usr/bin/env bash
# Local GitOps environment: kind + Argo CD + Argo Rollouts, then register the Application.
set -euo pipefail

REPO_URL="${1:?usage: bootstrap.sh <git repo URL that contains apps/payment-api>}"
CLUSTER="cloudscale-gitops"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

for bin in kind kubectl; do command -v "$bin" >/dev/null || { echo "missing: $bin" >&2; exit 1; }; done

kind get clusters | grep -qx "$CLUSTER" || kind create cluster --name "$CLUSTER"
kubectl config use-context "kind-$CLUSTER"
kubectl wait --for=condition=Ready node --all --timeout=120s

kubectl create namespace argocd --dry-run=client -o yaml | kubectl apply -f -
kubectl apply --server-side --force-conflicts -n argocd \
  -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml

kubectl create namespace argo-rollouts --dry-run=client -o yaml | kubectl apply -f -
kubectl apply --server-side -n argo-rollouts \
  -f https://github.com/argoproj/argo-rollouts/releases/latest/download/install.yaml

kubectl -n argocd rollout status deploy/argocd-server --timeout=300s
kubectl -n argocd rollout status deploy/argocd-repo-server --timeout=300s

kubectl apply -f "$ROOT/apps/namespace.yaml"
kubectl apply -f "$ROOT/argocd/notifications-cm.yaml"
sed "s|REPO_URL|$REPO_URL|" "$ROOT/argocd/application.yaml" | kubectl apply -f -

echo "done. watch: kubectl -n production get rollout,pods"
