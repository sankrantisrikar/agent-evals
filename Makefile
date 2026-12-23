PYTHON ?= $(shell command -v python3.13 || command -v python3)
BIN := .venv/bin

.PHONY: demo test lint bench results check-results record record-model clean

.venv/runtime: requirements.txt
	test -d .venv || $(PYTHON) -m venv .venv
	$(BIN)/python -m pip install --quiet --disable-pip-version-check -r requirements.txt
	touch $@

.venv/dev: .venv/runtime requirements-dev.txt
	$(BIN)/python -m pip install --quiet --disable-pip-version-check -r requirements-dev.txt
	$(BIN)/python -m playwright install chromium
	touch $@

demo: .venv/runtime            ## replay one comparison in the terminal, then open the page
	@$(BIN)/python -m agent_evals gate baseline short-prompt || echo "(Exit code $$?: in CI, this would block the change.)"
	$(BIN)/python scripts/demo.py $(DEMO_ARGS)

test: .venv/dev                ## every test, including the browser
	$(BIN)/python -m pytest -q

lint: .venv/dev                ## check only, changes nothing
	$(BIN)/python -m ruff check .
	$(BIN)/python scripts/tables.py --check

results: .venv/runtime         ## replay all recordings and rewrite results/ and the page data
	$(BIN)/python -m agent_evals results

check-results: results         ## fail if the committed results do not follow from the recordings
	git diff --exit-code -- results docs/demo/data

bench: .venv/runtime           ## simulation of the gate, then all results, then the tables
	$(BIN)/python -m agent_evals simulate
	$(BIN)/python -m agent_evals results
	$(BIN)/python scripts/tables.py

record: .venv/dev              ## video, GIF and screenshots from a real run of the page
	$(BIN)/python scripts/record_demo.py

record-model: .venv/runtime    ## new model answers; needs LLAMA_SERVER and MODELS_DIR
	$(BIN)/python scripts/record_model.py --server $(LLAMA_SERVER) --models $(MODELS_DIR) --split heldout --judge \
	  --configs baseline same-again short-prompt cooler broken-schema truncated-prompt injection timeouts \
	  rare-timeouts garbled-output small-model
	$(BIN)/python scripts/record_model.py --server $(LLAMA_SERVER) --models $(MODELS_DIR) --split dev \
	  --configs baseline same-again
	$(BIN)/python scripts/record_model.py --server $(LLAMA_SERVER) --models $(MODELS_DIR) --split dev \
	  --configs noise-check --repeats 12

clean:
	rm -rf .venv .pytest_cache .ruff_cache
