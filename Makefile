.PHONY: up down receiver test

up:
	./scripts/bootstrap.sh $(REPO_URL)

down:
	kind delete cluster --name cloudscale-gitops

receiver:
	cd audit-receiver && uvicorn gitops_audit_receiver:app --port 8000

test:
	cd audit-receiver && pytest -q
