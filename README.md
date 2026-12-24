# Twiggy Genie (backend core)

## Run
    python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
    pip install -r backend/requirements.txt
    python scripts/import_dataset.py path/to/dataset    # check MAP in the script first
    cd backend && uvicorn app.main:app --reload
Test: `cd backend && python -m pytest -q`

SQLite is used unless DATABASE_URL is set (export it; .env is not loaded automatically).

## Evaluation token and MCP
    curl -X POST localhost:8000/api/eval/token -H "Content-Type: application/json" \
      -d '{"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500}'
In MCP Inspector (`npx @modelcontextprotocol/inspector`) choose Streamable HTTP,
URL `http://localhost:8000/mcp`, and use the token as the Bearer token.

## Status
Done: eval token, 8 MCP tools, diet/allergen guardrails, confirmation flow, order simulator, safety tests.
Assumed: dataset field names; travel time of 3 min per km.
Pending: sign up/login, addresses, REST commerce routes, Alembic, LangGraph agent,
React UI, evaluation script (no results yet), ARCHITECTURE.md, deployment, rate limiting.

## AI usage log
Initial backend code generated with Claude.
