SHELL ?= /bin/sh
.DEFAULT_GOAL := help

# ── Configuration & Paths ────────────────────────────────────────────────────
PRESET ?= linux-clang-release
PYTHON_VERSION ?= 3.12

VENV_DIR ?= $(CURDIR)/venv
VENV_PYTHON := $(VENV_DIR)/bin/python

VCPKG_ROOT := $(CURDIR)/vcpkg_installed/x64-linux-dynamic
VCPKG_BIN := $(VCPKG_ROOT)/bin
VCPKG_LIB := $(VCPKG_ROOT)/lib

FALCON_DB_CLI := $(VCPKG_BIN)/falcon-db-cli
FALCON_TEST := $(VCPKG_BIN)/falcon-test
FALCON_DATABASE_URL ?= postgresql://falcon_test:falcon_test_password@127.0.0.1:5432/falcon_test

QARRAY_PLUGIN_PATH ?= $(VCPKG_LIB)/libqarray_plugin.so
ISS_LIB_PATH ?= $(dir $(QARRAY_PLUGIN_PATH))
ISS_BIN ?= $(shell command -v instrument-script-server 2>/dev/null || echo /opt/falcon/bin/instrument-script-server)
HUB_BIN ?= $(shell command -v instrument-hub 2>/dev/null || echo /opt/falcon/bin/instrument-hub)

SHUTTLE_CONFIG ?= shuttle-configs/shuttle_configuration.json
GUI_SCRIPT ?= $(CURDIR)/scripts/qarray_interactive_notebook.py

# ── Environment Checks ───────────────────────────────────────────────────────
# Fall back to project-local .tmp if system /tmp is mounted noexec
BUILD_TMPDIR := $(shell \
  d=$${TMPDIR:-/tmp}; \
  if findmnt -no OPTIONS "$$d" 2>/dev/null | tr ',' '\n' | grep -qx noexec; then \
    echo "$(CURDIR)/.tmp"; \
  else \
    echo "$$d"; \
  fi)

CXX_SCAN_DEPS := $(shell command -v clang-scan-deps-18 2>/dev/null || command -v clang-scan-deps 2>/dev/null)
NEEDS_SCAN_DEPS := $(findstring clang,$(PRESET))

DOCKER_COMPOSE_BIN := $(shell \
  if docker compose version >/dev/null 2>&1; then echo "docker compose"; \
  elif command -v docker-compose >/dev/null 2>&1; then echo "docker-compose"; \
  fi)
DOCKER_COMPOSE := $(DOCKER_COMPOSE_BIN) -f $(CURDIR)/scripts/docker-compose.test.yml

.PHONY: help venv-setup venv-reset vcpkg-bootstrap clean \
        run-demo hub-start gui shuttle-gui \
        test test-e2e \
        check-compose docker-up docker-down docker-clean docker-logs docker-reset-db

# ── Help ─────────────────────────────────────────────────────────────────────
help: ## Show this help message
	@echo "QArray Charge Tuning Demo Build System"
	@echo "======================================"
	@echo ""
	@echo "Available targets:"
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z0-9_-]+:.*## / {printf "  make %-20s %s\n", $$1, $$2}' $(MAKEFILE_LIST)
	@echo ""
	@echo "Common overrides:"
	@echo "  PRESET=$(PRESET)"
	@echo "  SHUTTLE_CONFIG=$(SHUTTLE_CONFIG)"
	@echo ""
	@echo "Available CMake presets:"
	@cmake --list-presets=all 2>/dev/null || true

# ── Demo & GUIs ──────────────────────────────────────────────────────────────
run-demo: vcpkg-bootstrap docker-up ## Run end-to-end shuttle demo (override: SHUTTLE_CONFIG=path/to/file.json)
	@set -eu; \
	trap '$(MAKE) --no-print-directory docker-down' EXIT; \
	if [ ! -f "$(SHUTTLE_CONFIG)" ]; then \
		echo "Error: Config file '$(SHUTTLE_CONFIG)' not found."; \
		echo "Usage: make run-demo SHUTTLE_CONFIG=path/to/config.json"; \
		exit 1; \
	fi; \
	$(MAKE) --no-print-directory docker-reset-db; \
	export LD_LIBRARY_PATH="$(VCPKG_LIB):$${LD_LIBRARY_PATH:-}"; \
	export FALCON_DATABASE_URL="$(FALCON_DATABASE_URL)"; \
	./scripts/run-demo.sh "$(SHUTTLE_CONFIG)"

hub-start: ## Start NATS and instrument-hub standalone
	@mkdir -p generated-qarray-configs/hub_setup /tmp/falcon-hub
	@$(VENV_PYTHON) scripts/generate_device_config.py --n-dots 3 --seed 42 --output-dir generated-qarray-configs/hub_setup
	@if ! nc -z 127.0.0.1 4222 2>/dev/null; then \
		echo "Starting NATS (-js) container..."; \
		docker rm -f falcon-hub-nats 2>/dev/null || true; \
		docker run -d --name falcon-hub-nats -p 4222:4222 nats:latest -js; \
		sleep 2; \
	fi
	@PATH="$(VCPKG_BIN):$(VENV_DIR)/bin:$$PATH" \
	"$(HUB_BIN)" start \
		--hub-config "$(CURDIR)/generated-qarray-configs/hub_setup/hub_config.yaml" \
		--iss-binary "$(ISS_BIN)" \
		--iss-lib-path "$(ISS_LIB_PATH)" \
		--working-dir /tmp/falcon-hub

gui: venv-setup ## Launch interactive QArray Marimo notebook
	@echo "Launching QArray GUI..."
	@LD_LIBRARY_PATH="$(VCPKG_LIB):$$LD_LIBRARY_PATH" \
	"$(VENV_PYTHON)" -m marimo run "$(GUI_SCRIPT)"

# ── Environment & Dependencies ───────────────────────────────────────────────
venv-setup: ## Create ./venv (Python $(PYTHON_VERSION) via uv) and install dependencies
	@if ! command -v uv >/dev/null 2>&1; then \
		echo "ERROR: 'uv' is not installed. See https://docs.astral.sh/uv/"; \
		exit 1; \
	fi
	@if [ ! -x "$(VENV_PYTHON)" ]; then \
		echo "Creating $(VENV_DIR) with Python $(PYTHON_VERSION) via uv..."; \
		uv venv --python $(PYTHON_VERSION) $(VENV_DIR); \
	fi
	@echo "Syncing Python dependencies into $(VENV_DIR)..."
	@uv pip install --quiet --python $(VENV_PYTHON) -r scripts/requirements.txt
	@echo "✓ Python dependencies installed ($$($(VENV_PYTHON) --version))"

venv-reset: ## Recreate ./venv from scratch
	@echo "Recreating $(VENV_DIR) from scratch..."
	@uv venv --python $(PYTHON_VERSION) --clear $(VENV_DIR)
	@uv pip install --python $(VENV_PYTHON) -r scripts/requirements.txt
	@echo "✓ venv reset"

vcpkg-bootstrap: venv-setup ## Bootstrap vcpkg and install C++ ports (PRESET=$(PRESET))
	@echo "Bootstrapping vcpkg..."
	@if [ "$(BUILD_TMPDIR)" != "$${TMPDIR:-/tmp}" ]; then \
		mkdir -p "$(BUILD_TMPDIR)"; \
		echo "NOTE: $${TMPDIR:-/tmp} is mounted noexec; using $(BUILD_TMPDIR) for vcpkg temp files."; \
	fi
	@if [ -n "$(NEEDS_SCAN_DEPS)" ] && [ -z "$(CXX_SCAN_DEPS)" ]; then \
		echo "WARNING: clang-scan-deps not found. Install via: sudo apt install clang-tools-18"; \
	fi
	TMPDIR=$(BUILD_TMPDIR) FALCON_QARRAY_PYTHON=$(VENV_PYTHON) \
	MAKELEVEL=0 cmake -D PRESET=$(PRESET) -P cmake/bootstrap/bootstrap-vcpkg.cmake

clean: ## Remove build, vcpkg_installed, and venv directories
	@echo "Cleaning all build artifacts..."
	rm -rf build vcpkg_installed venv
	@echo "✓ Clean complete"

# ── Testing ──────────────────────────────────────────────────────────────────
test: vcpkg-bootstrap docker-up ## Run all Falcon unit tests against PostgreSQL
	@echo "Running Falcon tests for $(PRESET)..."
	@set -eu; \
	trap '$(MAKE) --no-print-directory docker-down' EXIT; \
	export LD_LIBRARY_PATH="$(VCPKG_LIB):$${LD_LIBRARY_PATH:-}"; \
	export FALCON_DATABASE_URL="$(FALCON_DATABASE_URL)"; \
	find "$(CURDIR)/libs" \
		-type d -name .falcon -prune -o \
		-type d -name tests -print -prune | \
	while IFS= read -r testdir; do \
		echo ""; \
		echo "==> $$testdir"; \
		find "$$testdir" \
			-type d -name .falcon -prune -o \
			-type f -name "*.fal" -print | sort | \
		while IFS= read -r testfile; do \
			echo "========================================"; \
			echo "Running $$testfile"; \
			$(MAKE) --no-print-directory docker-reset-db </dev/null; \
			"$(FALCON_TEST)" "$$testfile" </dev/null || exit 1; \
		done || exit 1; \
	done

test-e2e: vcpkg-bootstrap ## Run end-to-end NATS + instrument-hub roundtrip tests
	@N_DOTS=3 TEST_FILE="$(CURDIR)/tests/test_e2e_roundtrip.fal" bash scripts/run_e2e_roundtrip.sh
	@N_DOTS=6 TEST_FILE="$(CURDIR)/tests/test_e2e_multi_sensor.fal" bash scripts/run_e2e_roundtrip.sh

# ── Docker (PostgreSQL) ──────────────────────────────────────────────────────
check-compose:
	@if [ -z "$(DOCKER_COMPOSE_BIN)" ]; then \
		echo "ERROR: Docker Compose not found ('docker compose' or 'docker-compose')."; \
		echo "See https://docs.docker.com/engine/install/ for installation instructions."; \
		exit 1; \
	fi

docker-up: check-compose
	@echo "Starting PostgreSQL test database..."
	@$(DOCKER_COMPOSE) up -d
	@for i in 1 2 3 4 5; do \
		if $(DOCKER_COMPOSE) exec -T postgres pg_isready -U falcon_test >/dev/null 2>&1; then \
			echo "✓ PostgreSQL is ready"; \
			exit 0; \
		fi; \
		sleep 2; \
	done; \
	echo "✗ PostgreSQL failed to start"; exit 1

docker-down: check-compose
	@$(DOCKER_COMPOSE) down
	@echo "✓ PostgreSQL stopped"

docker-clean: check-compose
	@$(DOCKER_COMPOSE) down -v
	@echo "✓ PostgreSQL data cleaned"

docker-logs: check-compose
	@$(DOCKER_COMPOSE) logs -f postgres

docker-reset-db: check-compose
	@echo "Resetting PostgreSQL test database..."
	@$(DOCKER_COMPOSE) exec -T postgres \
		psql -v ON_ERROR_STOP=1 -U falcon_test -d falcon_test \
		-c "DROP SCHEMA IF EXISTS public CASCADE; CREATE SCHEMA public;"
	@FALCON_DATABASE_URL="$(FALCON_DATABASE_URL)" \
	  LD_LIBRARY_PATH="$(VCPKG_LIB):$$LD_LIBRARY_PATH" \
	  "$(FALCON_DB_CLI)" init
	@echo "✓ Database ready."
