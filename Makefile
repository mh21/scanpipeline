# --user 0: the images default to a non-root uid that cannot write the
# host-owned workspace mount; under rootless podman, container 0 maps to the
# invoking user, so installs and caches land with correct ownership.
PODMAN_RUN = podman run --rm --user 0 -v $(PWD):/workdir:z -w /workdir
IMAGE_PYTHON = registry.access.redhat.com/hi/python:3.14-builder
IMAGE_NODE = registry.access.redhat.com/hi/nodejs:latest

# Command sequences, defined once and shared between -host and container targets
# (the python image ships no make, so containers run these via sh -c).
RUFF_FIX_CYCLE = ruff check --fix . || true && ruff format . && ruff check --fix . || true && ruff format .

# Bare targets: run natively on the host.
.PHONY: setup
setup:
	python3 -m venv .venv
	.venv/bin/python -m pip install -e ".[dev]"

.PHONY: check-host
check-host:
	ruff check .
	npx prettier@3 --check .

.PHONY: test-host
test-host:
	python3 -m unittest discover

.PHONY: fmt-host
fmt-host:
	$(RUFF_FIX_CYCLE)
	npx prettier@3 --write .

# Default targets: always inside the specialized container images —
# identical locally and in CI.
#
# TODO: the python image ships none of the external tool stack (tesseract,
# qpdf, poppler, ImageMagick, enchant, deskew), so it runs ruff and the unit
# tests only. Integration tests needing the tool stack will be split out as
# host-run targets — decision pending with the engine investigation.
.PHONY: check
check:
	$(PODMAN_RUN) $(IMAGE_PYTHON) sh -c 'python3 -m pip install -q -e ".[dev]" && ruff check .'
	$(PODMAN_RUN) $(IMAGE_NODE) sh -c 'npx prettier@3 --check .'

.PHONY: test
test:
	$(PODMAN_RUN) $(IMAGE_PYTHON) sh -c 'python3 -m pip install -q -e ".[dev]" && python3 -m unittest discover'

.PHONY: fmt
fmt:
	$(PODMAN_RUN) $(IMAGE_PYTHON) sh -c 'python3 -m pip install -q -e ".[dev]" && $(RUFF_FIX_CYCLE)'
	$(PODMAN_RUN) $(IMAGE_NODE) sh -c 'npx prettier@3 --write .'
