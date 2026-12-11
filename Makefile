.PHONY: install serve test smoke clean

install:
	python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt

serve:
	.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000

test:
	.venv/bin/python -m pytest tests -q

smoke:
	bash scripts/smoke_test.sh

clean:
	rm -rf data test_assets __pycache__ .pytest_cache
