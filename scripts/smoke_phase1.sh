#!/usr/bin/env bash
# Phase 1 smoke test: add an RSS source, trigger a fetch, verify articles appear.
set -euo pipefail

API="${API:-http://localhost:8000/api/v1}"

echo "==> 1. Health check"
curl -fsS http://localhost:8000/health
echo

echo "==> 2. List sources (expect [])"
curl -fsS "$API/sources" | head -c 200; echo

echo "==> 3. Add a test RSS source"
SOURCE=$(curl -fsS -X POST "$API/sources" \
  -H 'Content-Type: application/json' \
  -d '{"name":"Lenta.ru — Россия","url":"https://lenta.ru/rss/news"}')
echo "$SOURCE"
SID=$(echo "$SOURCE" | python3 -c "import sys, json; print(json.load(sys.stdin)['id'])")
echo "Source ID: $SID"

echo "==> 4. Trigger fetch"
curl -fsS -X POST "$API/sources/$SID/fetch"
echo

echo "==> 5. Wait 30s for fetch + extract..."
sleep 30

echo "==> 6. List articles"
curl -fsS "$API/articles?limit=5" | python3 -m json.tool | head -40

echo "==> 7. Counts by status"
curl -fsS "$API/articles?limit=200" | python3 -c "
import sys, json, collections
arts = json.load(sys.stdin)
print('Total:', len(arts))
print('By status:', dict(collections.Counter(a['status'] for a in arts)))
"
