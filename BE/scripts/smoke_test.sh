#!/usr/bin/env bash
# Terminal checks for CodeMedic API. Usage:
#   ./scripts/smoke_test.sh
#   ./scripts/smoke_test.sh http://127.0.0.1:8000
#
# Start the backend first:
#   cd BE && source .venv/bin/activate && python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8000

set -euo pipefail
BASE="${1:-http://127.0.0.1:8000}"
JQ=$(command -v jq || true)

_json() {
  if [[ -n "$JQ" ]]; then
    echo "$1" | jq .
  else
    echo "$1"
  fi
}

echo "=== 1) GET $BASE/health ==="
H=$(curl -sS -w '\nHTTP:%{http_code}' "$BASE/health") || true
echo "$H"
echo

echo "=== 2) POST /analyze/code — Python bare except (expect bugs + ollama_available field) ==="
R2=$(curl -sS -X POST "$BASE/analyze/code" \
  -H 'Content-Type: application/json' \
  -d '{"code":"def f():\n    try:\n        pass\n    except:\n        pass\n","language":"python"}')
_json "$R2"
echo

echo "=== 3) POST /analyze/code — Python syntax error ==="
R3=$(curl -sS -X POST "$BASE/analyze/code" \
  -H 'Content-Type: application/json' \
  -d '{"code":"def bad(\n","language":"python"}')
_json "$R3"
echo

echo "=== 4) POST /analyze/code — JavaScript (eval + var) ==="
R4=$(curl -sS -X POST "$BASE/analyze/code" \
  -H 'Content-Type: application/json' \
  -d '{"code":"function x(a){ return eval(a); }\nvar y = 1;\n","language":"javascript"}')
_json "$R4"
echo

echo "=== 4b) POST /analyze/code — JavaScript full demo (eval + innerHTML + var) ==="
R4B=$(curl -sS -X POST "$BASE/analyze/code" \
  -H 'Content-Type: application/json' \
  -d '{"code":"function runUserCode(input) { return eval(input); }\nfunction show(el, name) {\n  el.innerHTML = \"<p>Hello \" + name + \"</p>\";\n}\nfunction legacy() {\n  var n = 0;\n  return n;\n}\n","language":"javascript"}')
_json "$R4B"
if [[ -n "$JQ" ]]; then
  echo "$R4B" | jq -e '.fixed_code | contains("JSON.parse") and contains("textContent") and (contains("eval(") | not)' >/dev/null \
    && echo "JS fix checks: OK" || echo "JS fix checks: review fixed_code manually"
fi
echo

echo "=== 5) POST /analyze/code — auto language (null) ==="
R5=$(curl -sS -X POST "$BASE/analyze/code" \
  -H 'Content-Type: application/json' \
  -d '{"code":"def hello(): pass\n","language":null}')
_json "$R5"
echo

echo "=== 6) Ollama host (optional) ==="
if curl -sS -m 2 "http://localhost:11434/api/tags" >/dev/null 2>&1; then
  echo "localhost:11434 responds (Ollama may be up)."
else
  echo "localhost:11434 not reachable (rule-only mode expected)."
fi

echo "=== Done ==="
