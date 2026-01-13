.PHONY: up down logs test clean install dev


export WEBHOOK_SECRET ?= testsecret
export DATABASE_URL ?= sqlite:////data/app.db
export LOG_LEVEL ?= INFO


up:
	docker compose up -d --build

down:
	docker compose down -v

logs:
	docker compose logs -f api


install:
	pip install -r requirements.txt

dev:
	uvicorn app.main:app --reload --host 0.0.0.0 --port 8000


test:
	WEBHOOK_SECRET=testsecret DATABASE_URL=sqlite:///test.db pytest tests/ -v

test-coverage:
	WEBHOOK_SECRET=testsecret DATABASE_URL=sqlite:///test.db pytest tests/ -v --cov=app --cov-report=term-missing


clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	find . -type f -name "*.db" -delete 2>/dev/null || true
	docker compose down -v --rmi local 2>/dev/null || true


lint:
	ruff check app/ tests/

format:
	ruff format app/ tests/


health:
	@echo "Checking liveness..."
	@curl -sf http://localhost:8000/health/live && echo " OK" || echo " FAILED"
	@echo "Checking readiness..."
	@curl -sf http://localhost:8000/health/ready && echo " OK" || echo " FAILED"


sign:
	@echo "Computing signature for: $(BODY)"
	@python -c "import hmac, hashlib; print(hmac.new('$(WEBHOOK_SECRET)'.encode(), '$(BODY)'.encode(), hashlib.sha256).hexdigest())"
