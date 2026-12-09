.PHONY: local-up local-down health e2e test test-go test-python lint lint-go lint-python sast sast-go sast-python sca terraform-fmt terraform-check

.PHONY: phase4-up phase4-resume phase4-pause phase4-sync phase4-init phase4-open phase4-check phase4-e2e phase4-incident phase4-status
phase4-up:
	bash scripts/local/up.sh
phase4-resume:
	bash scripts/local/resume.sh
phase4-pause:
	bash scripts/local/pause.sh
phase4-sync:
	bash scripts/local/snapshot.sh
	kubectl -n argocd annotate application fase04-root argocd.argoproj.io/refresh=hard --overwrite
	kubectl -n argocd annotate application togglemaster-local argocd.argoproj.io/refresh=hard --overwrite
phase4-init:
	bash scripts/local/init-data.sh
phase4-open:
	bash scripts/local/open.sh
phase4-check:
	bash scripts/local/check.sh
phase4-e2e:
	python3 scripts/local/e2e.py
phase4-incident:
	bash scripts/local/incident.sh
phase4-status:
	kubectl get applications -n argocd
	kubectl get pods -n togglemaster
	kubectl get pods -n observability

phase4-traffic:
	python3 scripts/local/traffic.py --seconds 180

phase4-validate:
	bash scripts/local/test-all.sh

GO_IMAGE ?= golang:1.26-alpine
PYTHON_IMAGE ?= python:3.11-slim
TERRAFORM_IMAGE ?= hashicorp/terraform:1.13.3

local-up:
	docker compose up --build -d

local-down:
	docker compose down

health:
	@for port in 8001 8002 8003 8004 8005; do \
		printf 'porta %s: ' "$$port"; \
		curl --retry 20 --retry-delay 1 --retry-connrefused -fsS "http://localhost:$$port/health"; \
		printf '\n'; \
	done

e2e:
	./scripts/comprovacao-e2e.sh

test: test-go test-python

test-go:
	docker run --rm -v "$(CURDIR)/auth-service:/src" -w /src $(GO_IMAGE) go test ./...
	docker run --rm -v "$(CURDIR)/evaluation-service:/src" -w /src $(GO_IMAGE) go test ./...

test-python:
	@for service in flag-service targeting-service analytics-service; do \
		docker run --rm -v "$(CURDIR)/$$service:/app" -w /app $(PYTHON_IMAGE) \
			sh -c 'pip install --quiet --disable-pip-version-check -r requirements.txt pytest && pytest -q' || exit 1; \
	done

lint: lint-go lint-python

lint-go:
	docker run --rm -v "$(CURDIR)/auth-service:/app" -w /app golangci/golangci-lint:latest golangci-lint run ./...
	docker run --rm -v "$(CURDIR)/evaluation-service:/app" -w /app golangci/golangci-lint:latest golangci-lint run ./...

lint-python:
	docker run --rm -v "$(CURDIR):/workspace" -w /workspace $(PYTHON_IMAGE) \
		sh -c 'pip install --quiet --disable-pip-version-check ruff && ruff check flag-service targeting-service analytics-service'

sast: sast-go sast-python

sast-go:
	docker run --rm -v "$(CURDIR)/auth-service:/app" -w /app securego/gosec:latest -severity medium -confidence medium ./...
	docker run --rm -v "$(CURDIR)/evaluation-service:/app" -w /app securego/gosec:latest -severity medium -confidence medium ./...

sast-python:
	docker run --rm -v "$(CURDIR):/workspace" -w /workspace $(PYTHON_IMAGE) \
		sh -c 'pip install --quiet --disable-pip-version-check bandit && bandit -r flag-service targeting-service analytics-service -x "*/tests/*"'

sca:
	docker run --rm -v "$(CURDIR):/workspace" -w /workspace aquasec/trivy:latest \
		fs --scanners vuln --severity CRITICAL --exit-code 1 --skip-dirs .git /workspace

terraform-fmt:
	docker run --rm --user "$$(id -u):$$(id -g)" -v "$(CURDIR):/workspace" -w /workspace/infra-aws $(TERRAFORM_IMAGE) fmt -recursive

terraform-check:
	docker run --rm --user "$$(id -u):$$(id -g)" -v "$(CURDIR):/workspace" -w /workspace/infra-aws $(TERRAFORM_IMAGE) fmt -check -recursive
	docker run --rm --user "$$(id -u):$$(id -g)" \
		-e HOME=/tmp \
		-e TF_DATA_DIR=/tmp/terraform-data \
		-v "$(CURDIR):/workspace" \
		-w /workspace/infra-aws \
		--entrypoint sh \
		$(TERRAFORM_IMAGE) \
		-c 'terraform init -backend=false -input=false && terraform validate'
.PHONY: aws-preflight aws-build aws-platform aws-secrets aws-init aws-sync aws-open aws-validate aws-check
aws-preflight:
	bash -c 'source scripts/aws/common.sh && assert_account && .local/venv/bin/python scripts/aws/preflight.py'
aws-build:
	bash scripts/aws/build.sh
aws-platform:
	bash scripts/aws/platform.sh
aws-secrets:
	bash scripts/aws/secrets.sh
aws-init:
	bash scripts/aws/init-data.sh
aws-sync:
	bash scripts/aws/sync.sh
aws-open:
	bash scripts/aws/open.sh
aws-validate:
	bash scripts/aws/validate.sh
aws-check:
	bash scripts/aws/check.sh
.PHONY: aws-pipeline aws-security
aws-pipeline:
	bash scripts/aws/pipeline.sh
aws-security:
	bash scripts/aws/security.sh
.PHONY: aws-resume
aws-resume:
	bash scripts/aws/resume.sh
