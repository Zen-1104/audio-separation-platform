#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${ROOT}/.environments/nature/bin/python"
LOG_DIR="${TMPDIR:-/tmp}/ai-audio-platform-local"
BACKEND_PORT="${BACKEND_PORT:-5001}"
FRONTEND_PORT="${FRONTEND_PORT:-3000}"

if [[ ! -x "$PYTHON" ]]; then
  echo "Project Python environment not found: $PYTHON" >&2
  exit 1
fi
if [[ ! -d "$ROOT/frontend/node_modules" ]]; then
  echo "Frontend dependencies are missing. From $ROOT/frontend run: npm ci" >&2
  exit 1
fi
if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
  echo "Node.js and npm are required to run the Vite frontend." >&2
  exit 1
fi
if ! command -v lsof >/dev/null 2>&1 || ! command -v curl >/dev/null 2>&1; then
  echo "This macOS launcher requires lsof and curl." >&2
  exit 1
fi
if ! "$PYTHON" -c 'import importlib.util, sys; required=("flask", "flask_cors", "librosa", "matplotlib", "numpy", "pandas", "soundfile", "torch", "torchaudio", "torchvision"); missing=[name for name in required if importlib.util.find_spec(name) is None]; print("Missing backend packages: " + ", ".join(missing), file=sys.stderr) if missing else None; sys.exit(bool(missing))'; then
  echo "The project Python environment is missing backend dependencies." >&2
  exit 1
fi

for port in "$BACKEND_PORT" "$FRONTEND_PORT"; do
  if lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "Port $port is already in use. Stop that service and retry; this launcher will not kill it." >&2
    exit 1
  fi
done

mkdir -p "$LOG_DIR"
backend_pid=""
frontend_pid=""
cleanup() {
  [[ -z "$frontend_pid" ]] || kill "$frontend_pid" 2>/dev/null || true
  [[ -z "$backend_pid" ]] || kill "$backend_pid" 2>/dev/null || true
  [[ -z "$frontend_pid" ]] || wait "$frontend_pid" 2>/dev/null || true
  [[ -z "$backend_pid" ]] || wait "$backend_pid" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

(
  cd "$ROOT/backend"
  export PYTHONPATH="$ROOT/backend${PYTHONPATH:+:$PYTHONPATH}"
  export PORT="$BACKEND_PORT"
  export MPLCONFIGDIR="${MPLCONFIGDIR:-${LOG_DIR}/matplotlib}"
  mkdir -p "$MPLCONFIGDIR"
  # Local development can exercise the explicitly labelled experimental option;
  # ESC-50 remains the selected/default classifier in the UI.
  export NATURE_DYMN10_ENABLED="${NATURE_DYMN10_ENABLED:-1}"
  exec "$PYTHON" -m Api.app
) >"$LOG_DIR/backend.log" 2>&1 &
backend_pid=$!

(
  cd "$ROOT/frontend"
  export VITE_API_URL="${VITE_API_URL:-}"
  export VITE_NATURE_DYMN10_EXPERIMENTAL="${VITE_NATURE_DYMN10_EXPERIMENTAL:-1}"
  exec npm run dev -- --host 127.0.0.1 --port "$FRONTEND_PORT" --strictPort
) >"$LOG_DIR/frontend.log" 2>&1 &
frontend_pid=$!

ready=0
for _ in $(seq 1 180); do
  if ! kill -0 "$backend_pid" 2>/dev/null || ! kill -0 "$frontend_pid" 2>/dev/null; then
    echo "A local service exited during startup. Logs: $LOG_DIR" >&2
    tail -n 60 "$LOG_DIR/backend.log" "$LOG_DIR/frontend.log" >&2 || true
    exit 1
  fi
  if curl -fsS "http://127.0.0.1:${BACKEND_PORT}/api/health" >/dev/null 2>&1 \
    && curl -fsS "http://127.0.0.1:${FRONTEND_PORT}/" >/dev/null 2>&1; then
    ready=1
    break
  fi
  sleep 1
done
if [[ "$ready" != 1 ]]; then
  echo "Services did not become ready within 180 seconds. Logs: $LOG_DIR" >&2
  tail -n 60 "$LOG_DIR/backend.log" "$LOG_DIR/frontend.log" >&2 || true
  exit 1
fi

echo "Frontend: http://127.0.0.1:${FRONTEND_PORT}/"
echo "Backend:  http://127.0.0.1:${BACKEND_PORT}/api/health"
echo "Logs:     $LOG_DIR"
echo "Press Ctrl-C to stop only the services started by this script."
wait "$backend_pid" "$frontend_pid"
