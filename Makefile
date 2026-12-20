# OracleResilience — developer command interface.
#
# Every target here wraps a real script under scripts/setup/ (or an
# existing scripts/backup/, scripts/data/ script) — nothing destructive
# runs by default. See docs/QUICKSTART.md for the full walkthrough.
#
# Oracle data is never touched by `make stop`/`make start`: those only
# manage the backend/frontend dev processes. Starting/stopping oracle-free
# itself is a separate, explicit, logged action — see `make db-start` /
# `make db-stop`.

.PHONY: doctor setup start stop restart status test logs backup-check credentials \
        db-start db-stop build clean-help help

help:
	@echo "OracleResilience — available commands:"
	@echo "  make doctor        Check environment prerequisites (Docker, Python, Node, disk, ports)"
	@echo "  make setup         Full idempotent setup: accounts, schema, RMAN config, dataset, deps"
	@echo "  make start         Start backend (:8001) + frontend (:3000) dev processes"
	@echo "  make stop          Stop backend + frontend dev processes (oracle-free untouched)"
	@echo "  make restart       stop then start"
	@echo "  make status        Show what's running"
	@echo "  make test          Run real health checks + secondary-copy integrity check + typecheck"
	@echo "  make logs          Tail backend + frontend logs (LOGS_SERVICE=backend|frontend, FOLLOW=1)"
	@echo "  make backup-check  Read-only: secondary-copy coverage + integrity, retention candidates (dry-run)"
	@echo "  make credentials   Show which .env credentials are set (never prints values) + rotation pointers"
	@echo "  make build         Production frontend build (next build)"
	@echo "  make db-start      Start oracle-free (non-destructive; explicit, not part of 'make start')"
	@echo "  make db-stop       Stop oracle-free (non-destructive; explicit, not part of 'make stop')"
	@echo "  make clean-help    Show what local cleanup is safe (never deletes anything itself)"

doctor:
	@scripts/setup/doctor.sh

setup:
	@scripts/setup/setup.sh

start:
	@scripts/setup/service_control.sh start

stop:
	@scripts/setup/service_control.sh stop

restart: stop start

status:
	@scripts/setup/service_control.sh status

test:
	@echo "=== health checks ==="
	@scripts/setup/health_check.sh
	@echo
	@echo "=== secondary-copy integrity (real re-hash of every synced piece) ==="
	@scripts/backup/verify_secondary.sh
	@echo
	@echo "=== frontend typecheck ==="
	@cd frontend && npx tsc --noEmit && echo "typecheck OK"

logs:
	@scripts/setup/service_control.sh logs $(LOGS_SERVICE) $(if $(FOLLOW),--follow,)

backup-check:
	@echo "=== secondary-copy coverage (real catalog vs. manifest) ==="
	@scripts/backup/verify_secondary.sh
	@echo
	@echo "=== retention candidates (dry-run — RMAN REPORT OBSOLETE, never deletes) ==="
	@scripts/backup/retention_secondary.sh

credentials:
	@scripts/setup/show_credentials.sh

build:
	@cd frontend && npm run build

db-start:
	@echo "Starting oracle-free (non-destructive — no data is recreated or removed)..."
	@docker start oracle-free

db-stop:
	@echo "Stopping oracle-free (non-destructive — container + volumes are preserved)..."
	@docker stop oracle-free

clean-help:
	@scripts/setup/cleanup_inventory.sh
