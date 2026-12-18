# Runbook

## A release looks wrong

1. `kubectl -n production get rollout payment-api` - phase `Paused` or `Degraded`?
2. Check the audit receiver or `kubectl -n argocd get app cloudscale-payment-api` for sync state.
3. Roll back through Git:

   ```bash
   git revert --no-edit <bad-sha>
   git push origin main
   ```

4. If Argo CD is slow to notice, force a refresh:

   ```bash
   kubectl -n argocd patch app cloudscale-payment-api --type merge \
     -p '{"metadata":{"annotations":{"argocd.argoproj.io/refresh":"hard"}}}'
   ```

## Argo CD shows `OutOfSync` forever

Usually a field mutated by another controller. Add the field to `ignoreDifferences` rather than disabling `selfHeal`.

## Receiver shows no events

Check the `notifications` controller logs: `kubectl -n argocd logs deploy/argocd-notifications-controller`. The service URL in `argocd/notifications-cm.yaml` must be reachable from inside the cluster.
