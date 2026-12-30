PYTHON ?= python
DOCKER_IMAGE ?= civicpulse:dev
REBUILD_MODE ?= synthetic
REBUILD_ARGS ?=
PRIVACY_ARGS ?=

.PHONY: pipeline test docker-build docker-run docker-test ingest validate warehouse dashboard rebuild privacy clean

pipeline:
	@$(PYTHON) -m pipeline

test:
	@$(PYTHON) -m pytest -v

docker-build:
	@docker build -t $(DOCKER_IMAGE) .

docker-run:
	@docker run --rm $(DOCKER_IMAGE)

docker-test: docker-build
	@docker run --rm -v "$(CURDIR)/tests:/app/tests:ro" $(DOCKER_IMAGE) python -m pytest -v

ingest:
	@$(PYTHON) -c "import sys; sys.exit('Reserved target: make ingest is scheduled for Week 2.')"

validate:
	@$(PYTHON) -c "import sys; sys.exit('Reserved target: make validate is scheduled for Week 2.')"

warehouse:
	@$(PYTHON) -c "import sys; sys.exit('Reserved target: make warehouse is scheduled for Week 2.')"

dashboard:
	@$(PYTHON) -c "import sys; sys.exit('Reserved target: make dashboard is scheduled for Week 3.')"

rebuild:
	@$(PYTHON) -m pipeline.rebuild --mode $(REBUILD_MODE) $(REBUILD_ARGS)

privacy:
	@$(PYTHON) -m pipeline.privacy $(PRIVACY_ARGS)

clean:
	@$(PYTHON) -c "import pathlib, shutil; [shutil.rmtree(p, ignore_errors=True) for p in pathlib.Path('.').rglob('__pycache__')]"
