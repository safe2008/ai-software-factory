# Dashboard on Kubernetes

Image: `factory-dashboard:0.2.0`, built from `factory/` (see `../../Dockerfile`):
the Python backend in `../backend` (read-only API + SSE) serving `../frontend`.
Namespace `factory`, one replica, non-root, read-only root filesystem.
Open http://factory-dashboard.127.0.0.1.nip.io/index.html (ingress-nginx) or
`kubectl -n factory port-forward svc/factory-dashboard 8000:80`.
The dashboard has no auth: do not put it on a public host.

## Build and load (kind)

    docker build -t factory-dashboard:0.2.0 factory
    kind load docker-image factory-dashboard:0.2.0 --name dogdock

## Demo (fake jobs from sim.py)

    kubectl apply -k factory/deploy/k8s/overlays/demo

## Real jobs

Pods cannot see your laptop's `factory/jobs`, so the real overlay serves a
PVC (mounted at `/data`) and `sync.sh` mirrors your local state into it:

    kubectl apply -k factory/deploy/k8s/overlays/real
    factory/deploy/k8s/sync.sh          # keep running: pushes on every change
    factory/deploy/k8s/sync.sh --once   # one push, then exit

The backend watches `/data` and streams a "change" event to open browsers, so
the dashboard updates as soon as a push lands. Install `fswatch` (`brew install fswatch`) for a push within about a
second; without it the script polls every 2 seconds (`INTERVAL=n` to change).
Files deleted locally are deleted in the pod too. `NS=...` sets the namespace.

Switching overlays: `kubectl delete ns factory`, then apply the other one.
