.PHONY: check lint typecheck test cov security build clean

check: lint typecheck test

lint:
	ruff check .

typecheck:
	mypy

test:
	pytest

security:
	bandit -q -r gitclaim
	pip-audit .

cov:
	pytest --cov --cov-report=term-missing

build:
	python -m build

clean:
	rm -rf build dist .coverage htmlcov .pytest_cache .ruff_cache .mypy_cache
