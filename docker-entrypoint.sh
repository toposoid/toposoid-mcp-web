cd /app/toposoid-mcp-web
source /root/.local/bin/env
uv run uvicorn  server:app --reload --host 0.0.0.0 --port 9025