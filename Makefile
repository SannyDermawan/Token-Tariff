PY ?= python3
.PHONY: setup test run probe verify summary run-all site
setup:   ; $(PY) -m pip install -r requirements.txt
test:    ; $(PY) -m pytest -q
run:     ; $(PY) -m harness.run_matrix
probe:   ; $(PY) -m harness.probe
verify:  ; $(PY) -m harness.verify
summary: ; $(PY) -m harness.summarize
run-all: setup test run probe summary verify
site:    ; cd site && npm install && npm run build
