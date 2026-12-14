#!/bin/bash
set -e

cd /app/toposoid-mcp-web
source /root/.local/bin/env
exec uv run uvicorn server:app --host 0.0.0.0 --port 9025