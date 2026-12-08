PYTHON ?= python

.PHONY: pipeline test ingest validate warehouse dashboard rebuild clean

pipeline:
	@$(PYTHON) -m pipeline

test:
	@$(PYTHON) -m pytest -q

ingest:
	@$(PYTHON) -c "import sys; sys.exit('Reserved target: make ingest is scheduled for Week 2.')"

validate:
	@$(PYTHON) -c "import sys; sys.exit('Reserved target: make validate is scheduled for Week 2.')"

warehouse:
	@$(PYTHON) -c "import sys; sys.exit('Reserved target: make warehouse is scheduled for Week 2.')"

dashboard:
	@$(PYTHON) -c "import sys; sys.exit('Reserved target: make dashboard is scheduled for Week 3.')"

rebuild:
	@$(PYTHON) -c "import sys; sys.exit('Reserved target: make rebuild is scheduled for Week 2-3.')"

clean:
	@$(PYTHON) -c "import pathlib, shutil; [shutil.rmtree(p, ignore_errors=True) for p in pathlib.Path('.').rglob('__pycache__')]"
