#!/usr/bin/env bash
# PocketPro family standard launcher — NYL workflow on SBA resources
set -euo pipefail

if [ -z "${BASH_VERSION:-}" ]; then
  if command -v bash >/dev/null 2>&1; then
    exec bash "$0" "$@"
  fi
  echo "[ERROR] Bash is required. Use Git Bash, WSL, or a real bash."
  exit 1
fi

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

# Verbose start (standard 7): numbered [step N] before every phase; silent
# terminal = script did not run. Network WiFi link primary, 127.0.0.1 second,
# never the loopback hostname (Windows can resolve it to ::1, another app).
START_SECONDS=$SECONDS
step() { echo; echo "[step $1] $2"; }
echo "================================================="
echo "PocketProSBA start — verbose, every step printed"
echo "================================================="
echo "  Folder:  $ROOT"
echo "  Command: ./start.sh $*"
echo "  Shell:   ${SHELL:-bash} (Git Bash on Windows)"
echo "  If you see NO output at all, this script did not run:"
echo "  PowerShell cannot run ./start.sh — use Git Bash."

APP_NAME="${POCKETPRO_APP:-PocketProSBA}"
REQUIRED_KEYS=("GEMINI_API_KEY")
ENV_TEMPLATE="${ENV_TEMPLATE:-.env.template}"
[[ -f "$ENV_TEMPLATE" ]] || ENV_TEMPLATE=".env.example"
BACKEND_ENV_EXAMPLE="${BACKEND_ENV_EXAMPLE:-backend/.env.example}"
COMPOSE_PROD="${COMPOSE_PROD:-docker-compose.yml}"
[[ -f docker-compose.prod.yml ]] && COMPOSE_PROD="docker-compose.prod.yml"
COMPOSE_DEV="${COMPOSE_DEV:-docker-compose.dev.yml}"
HEALTH_URL_DEV="${HEALTH_URL_DEV:-http://127.0.0.1:5000/api/health}"
HEALTH_URL_PROD="${HEALTH_URL_PROD:-http://127.0.0.1:5000/api/health}"
CHAT_URL_DEV="${CHAT_URL_DEV:-http://127.0.0.1:5000/api/chat}"
CHAT_URL_PROD="${CHAT_URL_PROD:-http://127.0.0.1:5000/api/chat}"
INIT_URL_DEV="${INIT_URL_DEV:-http://127.0.0.1:5000/api/startup_init}"
INIT_URL_PROD="${INIT_URL_PROD:-http://127.0.0.1:5000/api/startup_init}"
FRONT_URL_DEV="${FRONT_URL_DEV:-http://127.0.0.1:3000}"
FRONT_URL_PROD="${FRONT_URL_PROD:-http://127.0.0.1:3000}"
HEALTH_ATTEMPTS="${HEALTH_ATTEMPTS:-90}"
HEALTH_DELAY="${HEALTH_DELAY:-2}"

usage() {
  cat <<EOF
Usage: ./start.sh [flags]
Starts ${APP_NAME} with Docker Compose by default.

  --mode prod|dev   Compose file. Default: prod
  --host HOST       Bind host. Default: 0.0.0.0
  --port PORT       Backend port to try first. Default: 5000
                    If it is busy, PocketProSBA uses the next free port.
                    Nothing else is ever stopped to free a port.
  --local           Host process instead of Docker
  --docker          Force Docker Compose (default)
  --docker-arg ARG  Extra compose arg (repeatable)
  --build           Rebuild images on up
  --no-build        Up without --build
  --prune           Ignored: PocketProSBA never prunes Docker globally,
                    because that could remove other apps' containers
  --diag|--log      Tee compose/startup to logs/build-diag-<ts>.log
  --log-file FILE   Explicit log path
  --no-logfile      stdout/stderr only
  --smoke           Check PocketProSBA itself is answering, then chat smoke (default)
  --no-smoke        Skip chat smoke (identity check still runs)
  --test            After smoke, run property tests if present
  --open            Open frontend URL when healthy
  --no-open         Do not open browser
  --wait-only       Smoke existing stack; do not start
  --help            This message

Examples
  ./start.sh --mode dev --build --smoke --open
  ./sba-up.sh
  ./sba-down.sh
EOF
}

MODE=prod
HOST=0.0.0.0
PORT=""
CLI_PORT=""
RESOLVED_LOCAL_PORT=""
LOG_FILE=""
NO_LOGFILE=false
DOCKER=true
LOCAL=false
PRUNE=false
BUILD=true
BUILD_DIAG_LOG=false
SMOKE=true
RUN_TESTS=false
OPEN_BROWSER=false
WAIT_ONLY=false
DOCKER_ARGS=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode) shift; MODE="${1:-}" ;;
    --host) shift; HOST="${1:-}" ;;
    --port) shift; PORT="${1:-}"; CLI_PORT="$PORT" ;;
    --log-file) shift; LOG_FILE="${1:-}" ;;
    --no-logfile) NO_LOGFILE=true ;;
    --docker) DOCKER=true ;;
    --local) LOCAL=true; DOCKER=false ;;
    --docker-arg)
      shift
      [[ -z "${1:-}" ]] && { echo "Missing value for --docker-arg" >&2; usage; exit 1; }
      DOCKER_ARGS+=("$1")
      ;;
    --prune) PRUNE=true ;;
    --build) BUILD=true ;;
    --no-build) BUILD=false ;;
    --diag|--build-diag-log|--log) BUILD_DIAG_LOG=true ;;
    --smoke) SMOKE=true ;;
    --no-smoke) SMOKE=false ;;
    --test) RUN_TESTS=true ;;
    --open) OPEN_BROWSER=true ;;
    --no-open) OPEN_BROWSER=false ;;
    --wait-only) WAIT_ONLY=true ;;
    --help|-h) usage; exit 0 ;;
    --)
      shift
      while [[ $# -gt 0 ]]; do DOCKER_ARGS+=("$1"); shift; done
      break
      ;;
    *) echo "Unknown option: $1" >&2; usage; exit 1 ;;
  esac
  shift
done

step 1 "Reading your options"
echo "  Mode: $MODE  Docker: $DOCKER  Local: $LOCAL  Build: $BUILD  Bind: $HOST (0.0.0.0 = WiFi reachable)"
if [[ -z "$PORT" ]]; then
  PORT=5000
fi

# A port the user typed must be a real port number; say so plainly instead
# of failing later inside Docker or gunicorn with a cryptic message.
valid_port() {
  [[ "$1" =~ ^[0-9]+$ ]] && (( 10#$1 >= 1 && 10#$1 <= 65535 ))
}
if ! valid_port "$PORT"; then
  echo "[ERROR] --port \"$PORT\" is not a port number (1-65535). Example: ./start.sh --port 5000"
  exit 1
fi
PORT=$((10#$PORT))
[[ -n "$CLI_PORT" ]] && CLI_PORT="$PORT"

if [[ "$MODE" == "prod" ]]; then
  HEALTH_URL="$HEALTH_URL_PROD"
  CHAT_URL="$CHAT_URL_PROD"
  INIT_URL="$INIT_URL_PROD"
  FRONT_URL="$FRONT_URL_PROD"
else
  HEALTH_URL="$HEALTH_URL_DEV"
  CHAT_URL="$CHAT_URL_DEV"
  INIT_URL="$INIT_URL_DEV"
  FRONT_URL="$FRONT_URL_DEV"
fi

# Identity endpoint: /health answers with this app's own name
# ("PocketPro SBA"). A bare 200 from /api/health is not enough — another
# app could be answering on that port, and we must never call it ready,
# or POST startup/chat smoke requests to it.
IDENTITY_URL="${HEALTH_URL%/api/health}/health"

mkdir -p logs uploads chromadb_data

# Bounded runner: run_bounded SECONDS command... (124 = timed out).
run_bounded() {
  local limit="$1"; shift
  if [ "$(type -t "$1" 2>/dev/null)" != "function" ]; then
    if command -v timeout >/dev/null 2>&1; then timeout "$limit" "$@"; return $?; fi
    if command -v gtimeout >/dev/null 2>&1; then gtimeout "$limit" "$@"; return $?; fi
  fi
  "$@" & local pid=$! waited=0
  while kill -0 "$pid" 2>/dev/null; do
    if [ "$waited" -ge "$limit" ]; then
      kill "$pid" 2>/dev/null; sleep 2; kill -9 "$pid" 2>/dev/null
      wait "$pid" 2>/dev/null; return 124
    fi
    sleep 1; waited=$((waited + 1))
  done
  wait "$pid"; return $?
}

docker_daemon_ready() {
  command -v docker >/dev/null 2>&1 && run_bounded 15 docker info >/dev/null 2>&1
}

wait_for_docker() {
  local attempts="${1:-30}" delay="${2:-2}" i
  if ! command -v docker >/dev/null 2>&1; then
    echo "[ERROR] Docker CLI is not on PATH."
    return 1
  fi
  if docker_daemon_ready; then return 0; fi
  echo "[INFO] Waiting for Docker engine..."
  for ((i = 1; i <= attempts; i++)); do
    docker_daemon_ready && { echo "[INFO] Docker engine is ready."; return 0; }
    sleep "$delay"
  done
  echo "[ERROR] Cannot connect to the Docker daemon. Start Docker Desktop, then retry."
  return 1
}

# PocketPro family rule: never stop, remove, or prune another app's
# containers. A global Docker prune would do exactly that, so --prune is
# accepted for compatibility and deliberately does nothing.
docker_prune() {
  echo "[INFO] --prune ignored: PocketProSBA never prunes Docker globally,"
  echo "       because that could remove other apps' containers. Nothing was removed."
}

# Port-conflict rule: a port held by another app is never freed by killing
# it — the SBA host port bumps +1 until a free port is found (up to +10).
# A holder that is one of this stack's own containers is stale, so it is
# stopped and removed and the original port is kept. This runs immediately
# before compose up (not at the top of the script), so a holder that appears
# during a long --build cannot break the startup. There is deliberately no
# separate "clear the ports first" step: an unconditional clear would kill
# other apps' containers and processes before this resolver ever runs.
SBA_CONTAINERS=(pocketpro-backend pocketpro-frontend chromadb-production pocketpro-backend-dev pocketpro-frontend-dev chromadb-dev)

# Find a real Python 3 interpreter, as an array in PY_CMD (empty when none
# works). On Windows, `python3` is often the Microsoft Store stub (an App
# execution alias): `command -v` finds it, but running it only prints
# "Python was not found..." and exits non-zero. So a candidate only counts
# when it actually runs Python code. Tries python3, then python, then the
# py launcher. The result is cached for the life of the shell.
PY_CMD=()

find_python() {
  if [ "${#PY_CMD[@]}" -gt 0 ]; then
    return 0
  fi
  local cand
  if command -v py >/dev/null 2>&1 \
      && run_bounded 5 py -3 -c "import sys; sys.exit(0 if sys.version_info[0] == 3 else 1)" >/dev/null 2>&1; then
    PY_CMD=(py -3)
    return 0
  fi
  for cand in python python3; do
    if command -v "$cand" >/dev/null 2>&1 \
        && run_bounded 5 "$cand" -c "import sys; sys.exit(0 if sys.version_info[0] == 3 else 1)" >/dev/null 2>&1; then
      PY_CMD=("$cand")
      return 0
    fi
  done
  PY_CMD=()
  return 1
}

port_in_use() {
  local port="$1"

  # 1. Real bind test. We try to bind the port exactly as our server will:
  # a bind fails only when the port is really held. A connect test would be
  # wrong here — when a holder's accept queue is full, the connect times
  # out and looks "free" even though the port is taken.
  if find_python; then
    run_bounded 5 "${PY_CMD[@]}" -c 'import errno, socket, sys
port = int(sys.argv[1])
# Bind exactly as the server / Docker port publish will: all interfaces
# first (a holder bound only to the LAN address is still a holder), then
# loopback v4/v6. On Windows SO_REUSEADDR can succeed over a live
# listener, so ask for exclusive use there; elsewhere SO_REUSEADDR keeps
# a just-closed TIME_WAIT socket from reading as "busy" for a minute.
for family, addr in ((socket.AF_INET, ("0.0.0.0", port)),
                     (socket.AF_INET, ("127.0.0.1", port)),
                     (socket.AF_INET6, ("::1", port, 0, 0))):
    try:
        s = socket.socket(family, socket.SOCK_STREAM)
    except OSError:
        continue
    try:
        if sys.platform.startswith("win") and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(addr)
    except OSError as e:
        s.close()
        if e.errno in (errno.EADDRINUSE, getattr(errno, "WSAEADDRINUSE", -1)):
            sys.exit(0)
        continue
    s.close()
sys.exit(1)' "$port" 2>/dev/null
    return $?
  fi

  # 2. ss / netstat listener listings.
  if command -v ss >/dev/null 2>&1; then
    run_bounded 5 ss -ltn 2>/dev/null | grep -qE ":${port}[[:space:]]"
    return $?
  fi

  if command -v netstat >/dev/null 2>&1; then
    run_bounded 5 netstat -ltn 2>/dev/null | grep -qE ":${port}[[:space:]]"
    return $?
  fi

  # 3. Windows (Git Bash): ask PowerShell for a listener on the port.
  case "$(uname -s 2>/dev/null || echo unknown)" in
    MINGW*|MSYS*|CYGWIN*)
      if command -v powershell.exe >/dev/null 2>&1; then
        run_bounded 10 powershell.exe -NoProfile -NonInteractive -Command \
          "try { foreach (\$a in @('0.0.0.0','127.0.0.1')) { \$l=[Net.Sockets.TcpListener]::new([Net.IPAddress]::Parse(\$a),${port}); \$l.Start(); \$l.Stop() }; exit 1 } catch { exit 0 }" \
          >/dev/null 2>&1
        return $?
      fi
      ;;
  esac

  return 1
}

docker_holder_for_port() {
  local port="$1"
  command -v docker >/dev/null 2>&1 || return 0
  # `docker ps -a`, not `docker ps`: a created-but-not-running container
  # still holds its port mapping in Docker's allocator, so it is invisible
  # to `docker ps` (running only) yet compose would still fail to bind.
  # An exited container shows an empty Ports column, so it never matches.
  run_bounded 10 docker ps -a --format '{{.ID}} {{.Names}} {{.Ports}}' 2>/dev/null \
    | grep -E "(:|\\s)${port}->" | head -n 1 || true
}

# A container is only "ours" — safe to stop as stale — when Docker's own
# compose label says it was started from THIS checkout folder. The
# container names are generic (pocketpro-backend), so another PocketPro
# app could own a container with the same name; name alone never proves
# ownership. If ownership cannot be proven, the holder is foreign: we
# bump to the next port and leave it running.
container_is_ours() {
  local name="$1" workdir root_variants variant
  [[ " ${SBA_CONTAINERS[*]} " == *" $name "* ]] || return 1
  command -v docker >/dev/null 2>&1 || return 1
  workdir=$(run_bounded 10 docker inspect --format '{{ index .Config.Labels "com.docker.compose.project.working_dir" }}' "$name" 2>/dev/null) || return 1
  [[ -n "$workdir" && "$workdir" != "<no value>" ]] || return 1
  # Git Bash spells D:\apps\PocketProSBA as /d/apps/PocketProSBA; compare
  # every spelling of this folder, case-insensitively.
  root_variants=("$ROOT")
  if [[ "$ROOT" =~ ^/([a-zA-Z])/(.*)$ ]]; then
    root_variants+=("${BASH_REMATCH[1]}:/${BASH_REMATCH[2]}")
    root_variants+=("${BASH_REMATCH[1]}:\\${BASH_REMATCH[2]//\//\\}")
  fi
  for variant in "${root_variants[@]}"; do
    if [[ "$(printf '%s' "$workdir" | tr '[:upper:]' '[:lower:]')" == "$(printf '%s' "$variant" | tr '[:upper:]' '[:lower:]')" ]]; then
      return 0
    fi
  done
  return 1
}

# Ports already chosen for one service in this run are reserved: another
# service's +1 bump must never land on them.
RESERVED_PORTS=()
port_reserved() {
  local p
  for p in ${RESERVED_PORTS[@]+"${RESERVED_PORTS[@]}"}; do
    [[ "$p" == "$1" ]] && return 0
  done
  return 1
}

# resolve_host_port VAR DEFAULT LABEL — sets $VAR to a free host port.
resolve_host_port() {
  local var_name="$1" default_port="$2" label="$3"
  local port="$default_port" tries=0 stops=0 holder name
  if ! valid_port "$default_port"; then
    echo "[ERROR] The $label port \"$default_port\" is not a port number (1-65535)."
    return 1
  fi
  while (( tries <= 20 )); do
    if port_reserved "$port"; then
      port=$((port + 1)); tries=$((tries + 1)); continue
    fi
    holder=$(docker_holder_for_port "$port")
    if [[ -n "$holder" ]]; then
      name=$(awk '{print $2}' <<< "$holder")
      if container_is_ours "$name"; then
        # If stopping twice still leaves the holder there (e.g. something
        # recreates it), bump instead of looping forever.
        if (( stops >= 2 )); then
          echo "[WARN] $name still holds port $port after stopping — using the next free port instead."
          port=$((port + 1)); tries=$((tries + 1)); continue
        fi
        echo "[INFO] Stopping PocketProSBA's own stale container $name on port $port..."
        run_bounded 30 docker stop "$name" >/dev/null 2>&1 || true
        run_bounded 30 docker rm "$name" >/dev/null 2>&1 || true
        stops=$((stops + 1))
        sleep 1
        continue
      fi
      echo "[INFO] Port $port is busy — container $name is using it, so PocketProSBA ($label) will use the next free port instead. Nothing else was stopped."
      port=$((port + 1)); tries=$((tries + 1)); continue
    fi
    if port_in_use "$port"; then
      echo "[INFO] Port $port is busy — another app is using it, so PocketProSBA ($label) will use the next free port instead. Nothing else was stopped."
      port=$((port + 1)); tries=$((tries + 1)); continue
    fi
    break
  done
  if (( tries > 20 )); then
    echo "[ERROR] No free port found for $label near $default_port. Free a port near $default_port, or pick another with --port, then run ./start.sh again."
    return 1
  fi
  RESERVED_PORTS+=("$port")
  printf -v "$var_name" '%s' "$port"
  if [[ "$port" != "$default_port" ]]; then
    echo "[INFO] PocketProSBA $label will use port $port (port $default_port was busy)."
  fi
  return 0
}

resolve_host_ports() {
  step 5 "Checking ports (bind-test 0.0.0.0 + 127.0.0.1 + ::1; busy = plain message + next port, holder untouched)"
  # A port the user preset (env or --port) is the first port tried, never
  # a promise: if it is busy we bump +1 like any other busy port, instead
  # of handing a busy preset straight to Docker to fail on.
  local frontend_base="${FRONTEND_HOST_PORT:-3000}"
  local backend_base="${CLI_PORT:-${BACKEND_HOST_PORT:-5000}}"
  local chroma_base="${CHROMA_HOST_PORT:-8000}"
  RESERVED_PORTS=()
  resolve_host_port FRONTEND_HOST_PORT "$frontend_base" frontend || return 1
  resolve_host_port BACKEND_HOST_PORT "$backend_base" backend || return 1
  resolve_host_port CHROMA_HOST_PORT "$chroma_base" chromadb || return 1
  export FRONTEND_HOST_PORT BACKEND_HOST_PORT CHROMA_HOST_PORT
  # FRONTEND_URL is a CORS origin in the backend: if the frontend host port
  # bumped, the default 127.0.0.1:3000 origin would no longer match the page
  # the browser actually loaded. Follow the bump, but never override a
  # custom FRONTEND_URL the user set (e.g. a deployed URL).
  if [[ -z "${FRONTEND_URL:-}" || "$FRONTEND_URL" == "http://127.0.0.1:3000" ]]; then
    export FRONTEND_URL="http://127.0.0.1:${FRONTEND_HOST_PORT}"
  fi
  # Health/smoke URLs and the final ready line must follow the bumped ports.
  HEALTH_URL="http://127.0.0.1:${BACKEND_HOST_PORT}/api/health"
  IDENTITY_URL="http://127.0.0.1:${BACKEND_HOST_PORT}/health"
  CHAT_URL="http://127.0.0.1:${BACKEND_HOST_PORT}/api/chat"
  INIT_URL="http://127.0.0.1:${BACKEND_HOST_PORT}/api/startup_init"
  FRONT_URL="http://127.0.0.1:${FRONTEND_HOST_PORT}"
  echo "[INFO] Ports: frontend=${FRONTEND_HOST_PORT} backend=${BACKEND_HOST_PORT} chromadb=${CHROMA_HOST_PORT}"
}

# backend/.env.example ships with Windows (CRLF) line endings; sourcing a
# CRLF file makes bash try to run a stray carriage return and the whole
# start dies. Strip CRs while sourcing — the file on disk is untouched.
source_env_file() {
  # shellcheck disable=SC1090
  source <(tr -d '\r' < "$1")
}

ensure_env() {
  step 2 "Preparing folders and config (values never printed)"
  if [[ ! -f .env ]]; then
    if [[ -f "$ENV_TEMPLATE" ]]; then
      echo "[INFO] Creating .env from $ENV_TEMPLATE"
      cp "$ENV_TEMPLATE" .env
    else
      echo "[ERROR] Missing .env and $ENV_TEMPLATE"
      exit 1
    fi
  fi
  if [[ -f "$BACKEND_ENV_EXAMPLE" && ! -f backend/.env ]]; then
    echo "[INFO] Creating backend/.env from $BACKEND_ENV_EXAMPLE"
    cp "$BACKEND_ENV_EXAMPLE" backend/.env
  fi
  set -a
  source_env_file .env
  set +a
  # .env carries PORT=5000; it must not undo --port or a resolved
  # next-free-port choice made before we got here.
  if [[ -n "$RESOLVED_LOCAL_PORT" ]]; then
    PORT="$RESOLVED_LOCAL_PORT"
  elif [[ -n "$CLI_PORT" ]]; then
    PORT="$CLI_PORT"
  fi
  local key
  for key in "${REQUIRED_KEYS[@]}"; do
    local val="${!key:-}"
    if [[ -z "$val" || "$val" == "your_api_key_here" ]]; then
      echo "[ERROR] Missing $key in .env"
      exit 1
    fi
  done
  if [[ -z "${REACT_APP_BACKEND_URL:-}" ]]; then
    if [[ "$LOCAL" == true ]]; then
      export REACT_APP_BACKEND_URL="http://127.0.0.1:${PORT}"
    else
      export REACT_APP_BACKEND_URL="$FRONT_URL"
    fi
    echo "[INFO] REACT_APP_BACKEND_URL=${REACT_APP_BACKEND_URL}"
  fi
  export HOST PORT
  export FLASK_ENV="${FLASK_ENV:-production}"
  export FLASK_APP="${FLASK_APP:-wsgi:application}"
  export PYTHONPATH="$ROOT:$ROOT/backend:$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
}

compose_cmd() {
  if command -v docker-compose >/dev/null 2>&1; then
    echo "docker-compose"
  elif command -v docker >/dev/null 2>&1 && run_bounded 15 docker compose version >/dev/null 2>&1; then
    echo "docker compose"
  else
    echo ""
  fi
}

# Identity check, always before any ready URL is printed and before any
# startup/chat smoke POST: the server answering must name itself
# PocketPro SBA. Another app answering 200 on this port is a plain
# failure, never a pass — and it is left running, untouched.
wait_health() {
  local i body code
  if ! command -v curl >/dev/null 2>&1; then
    echo "[ERROR] curl is not on PATH, so PocketProSBA cannot check that the answering server is really PocketProSBA. Install curl, then run ./start.sh again."
    return 1
  fi
  echo "[INFO] Waiting for PocketProSBA to answer: $IDENTITY_URL"
  for ((i = 1; i <= HEALTH_ATTEMPTS; i++)); do
    body=$(curl -sS --connect-timeout 2 -m 5 -w $'\n%{http_code}' "$IDENTITY_URL" 2>/dev/null || true)
    code="${body##*$'\n'}"
    body="${body%$'\n'*}"
    if [[ "$code" == "200" && "$body" == *"PocketPro SBA"* ]]; then
      echo "[OK] PocketProSBA is answering ($i/${HEALTH_ATTEMPTS})"
      return 0
    fi
    if [[ "$code" == "200" ]]; then
      echo "[ERROR] Something else is answering at $IDENTITY_URL — it did not name itself PocketProSBA, so this is not PocketProSBA. It was left running. Run ./start.sh again and PocketProSBA will pick the next free port."
      return 1
    fi
    sleep "$HEALTH_DELAY"
  done
  echo "[ERROR] PocketProSBA did not answer at $IDENTITY_URL. Check the logs above, then run ./start.sh again."
  return 1
}

startup_init() {
  echo "[INFO] NYL-style workflow init: POST $INIT_URL"
  local code
  code=$(curl -sS --connect-timeout 2 -m 30 -o /tmp/sba_init_body -w "%{http_code}" -X POST \
    -H "Content-Type: application/json" \
    -d '{"force":true}' "$INIT_URL" || true)
  if [[ "$code" =~ ^2 ]]; then
    echo "[OK] startup_init HTTP $code"
    return 0
  fi
  echo "[WARN] startup_init not available (HTTP ${code:-000}) — using health + chat smoke"
  return 0
}

smoke_chat() {
  echo "[INFO] Chat smoke: POST $CHAT_URL"
  local body
  body=$(curl -sS --connect-timeout 2 -m 30 -X POST -H "Content-Type: application/json" \
    -d '{"message":"hello"}' "$CHAT_URL" || true)
  if [[ -z "$body" ]]; then
    echo "[ERROR] Chat smoke returned empty"
    return 1
  fi
  echo "[OK] Chat smoke returned payload (${#body} bytes)"
}

run_property_tests() {
  echo "[INFO] --test: property workflow tests"
  if [[ -f scripts/run_full_diag.sh ]]; then
    bash scripts/run_full_diag.sh
  elif [[ -d backend/tests ]] && command -v pytest >/dev/null 2>&1; then
    pytest backend/tests -q
  elif [[ -f health_check.py ]]; then
    run_bounded 120 python health_check.py
  else
    echo "[WARN] No property test runner found; health+chat smoke already ran."
  fi
}

open_front() {
  echo "[INFO] Opening $FRONT_URL"
  if command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$FRONT_URL" >/dev/null 2>&1 || true
  elif command -v open >/dev/null 2>&1; then
    open "$FRONT_URL" >/dev/null 2>&1 || true
  elif command -v start >/dev/null 2>&1; then
    start "$FRONT_URL" >/dev/null 2>&1 || true
  fi
}

# LAN IP (ipconfig equivalent): LAN_IP override wins; prefer 192.168 > 10 >
# 172.16-31; never loopback/link-local; empty = honest not-available.
lan_ip() {
  if [[ -n "${LAN_IP:-}" ]]; then echo "$LAN_IP"; return 0; fi
  if find_python; then
    run_bounded 5 "${PY_CMD[@]}" - <<'PYEOF'
import socket
cands=[]
try:
    s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.connect(("8.8.8.8",80))
    cands.append(s.getsockname()[0]); s.close()
except OSError: pass
try: cands += socket.gethostbyname_ex(socket.gethostname())[2]
except OSError: pass
def score(ip):
    p=ip.split(".")
    if len(p)!=4 or not all(x.isdigit() for x in p): return -1
    a,b=int(p[0]),int(p[1])
    return 3 if (a,b)==(192,168) else 2 if a==10 else 1 if a==172 and 16<=b<=31 else -1
best=max(cands,key=score,default="")
if score(best)>0: print(best)
PYEOF
  fi
}
# Network WiFi link FIRST (primary share link), local 127.0.0.1 second.
# Identity-probe backend /health on the LAN address; honest status either way.
print_links() {
  local front_port="$1" back_port="$2" ip body
  ip="$(lan_ip || true)"
  if [[ -n "$ip" ]]; then
    # Probe the frontend link itself (page + /api proxy), not just backend:
    # a verified backend with a dead frontend is a link Deo cannot log in on.
    body=$(curl -sS --connect-timeout 2 -m 5 "http://${ip}:${front_port}/api/health" 2>/dev/null || true)
    if [[ -n "$body" ]]; then
      echo "[OK] PocketProSBA network link (share via WiFi): http://${ip}:${front_port}  (verified answering as this app)"
    else
      echo "[OK] PocketProSBA network link (share via WiFi): http://${ip}:${front_port}  (not verified from here — if it does not open, allow Windows Firewall access for Docker/Python)"
    fi
  else
    echo "[OK] PocketProSBA network link (share via WiFi): not available (no LAN address found; local link below still works on this computer)"
  fi
  echo "[OK] PocketProSBA local link: http://127.0.0.1:${front_port}  (this computer only, identity-probed)"
  echo "[INFO] Backend health: http://127.0.0.1:${back_port}/api/health"
  echo "[INFO] Total start time: $((SECONDS-START_SECONDS))s"
}

# Frontend reachability: the backend naming itself is not proof the login
# page can be reached. Probe the page Deo actually opens and its same-origin
# /api proxy (the exact path login uses) before printing ready links.
wait_frontend() {
  local front_port="$1" i code body
  echo "[INFO] Waiting for PocketProSBA login page: http://127.0.0.1:${front_port}/ (and /api/health through it)"
  for ((i = 1; i <= HEALTH_ATTEMPTS; i++)); do
    code=$(curl -sS --connect-timeout 2 -m 5 -o /dev/null -w "%{http_code}" "http://127.0.0.1:${front_port}/" 2>/dev/null || true)
    body=$(curl -sS --connect-timeout 2 -m 5 "http://127.0.0.1:${front_port}/api/health" 2>/dev/null || true)
    if [[ "$code" == "200" && -n "$body" ]]; then
      echo "[OK] PocketProSBA login page reachable, /api proxy answering ($i/${HEALTH_ATTEMPTS})"
      return 0
    fi
    sleep "$HEALTH_DELAY"
  done
  echo "[ERROR] PocketProSBA backend is up but the login page at http://127.0.0.1:${front_port}/ cannot be reached (page HTTP ${code:-000}). The frontend container did not come up or its /api proxy is broken — check: docker compose ps, then docker compose logs frontend. No other app was stopped."
  return 1
}

post_start() {
  step 7 "Identity check — PocketProSBA must name itself (counted attempts)"
  # The identity check runs even with --no-smoke: no ready URL is ever
  # printed for a server that has not named itself PocketProSBA.
  wait_health || return 1
  if [[ "$LOCAL" == true ]]; then wait_frontend "$PORT" || return 1;
  else wait_frontend "${FRONTEND_HOST_PORT:-3000}" || return 1; fi
  if [[ "$SMOKE" == true ]]; then
    startup_init
    smoke_chat || return 1
  else
    echo "[INFO] Smoke skipped (--no-smoke); identity check still passed."
  fi
  [[ "$RUN_TESTS" == true ]] && run_property_tests
  [[ "$OPEN_BROWSER" == true ]] && open_front
  step 8 "Ready links — network WiFi first, local 127.0.0.1 second"
  if [[ "$LOCAL" == true ]]; then print_links "$PORT" "$PORT";
  else print_links "${FRONTEND_HOST_PORT:-3000}" "${BACKEND_HOST_PORT:-5000}"; fi
}

if [[ "$WAIT_ONLY" == true ]]; then
  post_start
  exit $?
fi

# Local mode resolves its port exactly like Docker mode: bind-tested,
# busy means next free port with a plain message, foreign holder left
# running. Done before ensure_env so .env cannot undo the choice.
if [[ "$LOCAL" == true ]]; then
  RESERVED_PORTS=()
  resolve_host_port RESOLVED_LOCAL_PORT "$PORT" backend || exit 1
  PORT="$RESOLVED_LOCAL_PORT"
  HEALTH_URL="http://127.0.0.1:${PORT}/api/health"
  IDENTITY_URL="http://127.0.0.1:${PORT}/health"
  CHAT_URL="http://127.0.0.1:${PORT}/api/chat"
  INIT_URL="http://127.0.0.1:${PORT}/api/startup_init"
  FRONT_URL="http://127.0.0.1:${PORT}"
fi

ensure_env

if [[ "$PRUNE" == true ]]; then
  docker_prune
fi

if [[ "$LOCAL" == true ]]; then
  step 6 "Starting PocketProSBA locally on $HOST:$PORT (0.0.0.0 = WiFi reachable)"
  echo "[INFO] Starting ${APP_NAME} locally..."
  if [[ -f backend/.env ]]; then
    set -a
    source_env_file backend/.env
    set +a
    # backend/.env also carries PORT=5000; the resolved port still wins.
    PORT="$RESOLVED_LOCAL_PORT"
    export PORT
  fi
  if [[ "$MODE" == "prod" ]]; then
    CMD=(gunicorn --config backend/gunicorn.conf.py --bind "$HOST:$PORT" wsgi:application)
  else
    export FLASK_ENV=development
    CMD=(gunicorn --bind "$HOST:$PORT" --reload --workers 1 --threads 4 --timeout 120 wsgi:application)
  fi
  if [[ "$NO_LOGFILE" == true ]]; then
    "${CMD[@]}" &
  else
    [[ -z "$LOG_FILE" ]] && LOG_FILE="logs/app-$(date +%Y%m%d-%H%M%S).log"
    mkdir -p "$(dirname "$LOG_FILE")"
    echo "[INFO] Logging to $LOG_FILE"
    "${CMD[@]}" 2>&1 | tee -a "$LOG_FILE" &
  fi
  post_start
  wait
  exit $?
fi

step 3 "Checking Docker runtime"
wait_for_docker 30 2 || { echo "FAILED at step 3: Docker not ready. Start Docker Desktop, then run ./start.sh again."; exit 1; }

if [[ "$MODE" == "prod" ]]; then
  COMPOSE_FILE="$COMPOSE_PROD"
else
  COMPOSE_FILE="$COMPOSE_DEV"
fi
[[ -f "$COMPOSE_FILE" ]] || { echo "[ERROR] Missing $COMPOSE_FILE"; exit 1; }

DOCKER_COMPOSE_CMD="$(compose_cmd)"
[[ -n "$DOCKER_COMPOSE_CMD" ]] || { echo "[ERROR] docker compose not found"; exit 1; }

UP_ARGS=(up -d)
# Build first, on its own: with `up --build` the port check would run before
# a ~16-minute build, and a holder appearing during the build would still
# break container startup. Building separately means resolve_host_ports below
# runs immediately before `up`.
if [[ "$BUILD" == true ]]; then
  step 4 "Building images (slow is not stuck — output streams below)"
  echo "[INFO] Building images..."
  if [[ "$BUILD_DIAG_LOG" == true ]]; then
    [[ -z "$LOG_FILE" ]] && LOG_FILE="logs/build-diag-$(date +%Y%m%d-%H%M%S).log"
    mkdir -p "$(dirname "$LOG_FILE")"
    echo "[INFO] Diagnostic log: $LOG_FILE"
    run_bounded 1800 $DOCKER_COMPOSE_CMD -f "$COMPOSE_FILE" build > >(tee -a "$LOG_FILE") 2>&1
  else
    run_bounded 1800 $DOCKER_COMPOSE_CMD -f "$COMPOSE_FILE" build || { echo "[ERROR] Docker build failed or took too long. Is Docker Desktop running?"; exit 1; }
  fi
fi

step 6 "Starting PocketProSBA (compose binds 0.0.0.0 for WiFi; chromadb loopback only)"
echo "[INFO] ${APP_NAME} compose=$COMPOSE_FILE mode=$MODE"
# Resolve immediately before up (after any build). If a holder grabbed a
# chosen port in between and compose fails to bind, re-resolve once and
# retry on the next free ports — the holder is never stopped.
UP_LOG=""
compose_up() {
  UP_LOG="$(mktemp)"
  local rc=0
  run_bounded 900 $DOCKER_COMPOSE_CMD -f "$COMPOSE_FILE" "${UP_ARGS[@]}" "${DOCKER_ARGS[@]}" >"$UP_LOG" 2>&1 || rc=$?
  cat "$UP_LOG"
  if [[ "$BUILD_DIAG_LOG" == true ]]; then
    [[ -z "$LOG_FILE" ]] && LOG_FILE="logs/build-diag-$(date +%Y%m%d-%H%M%S).log"
    mkdir -p "$(dirname "$LOG_FILE")"
    cat "$UP_LOG" >> "$LOG_FILE"
  fi
  return "$rc"
}

# +1 retry, bounded 10, only when Docker says a port is taken: bump the
# named port(s), re-resolve, retry. Never stop the other app.
attempt=0
while :; do
  resolve_host_ports || exit 1
  rc=0; compose_up || rc=$?
  if [[ "$rc" -eq 0 ]]; then rm -f "$UP_LOG"; break; fi
  if [[ "$rc" -eq 124 ]]; then
    rm -f "$UP_LOG"
    echo "[ERROR] Docker took too long to start and this stopped waiting. Check Docker Desktop is running, then run ./start.sh again. No other app was stopped."
    exit 1
  fi
  if grep -qiE "port is already allocated|address already in use|bind.*failed|ports are not available" "$UP_LOG" \
      && (( attempt < 10 )); then
    attempt=$((attempt + 1)); bumped=""
    if grep -q ":${FRONTEND_HOST_PORT}" "$UP_LOG"; then
      echo "[INFO] Port ${FRONTEND_HOST_PORT} is busy — using $((FRONTEND_HOST_PORT + 1)) for frontend instead. Nothing else was stopped."
      FRONTEND_HOST_PORT=$((FRONTEND_HOST_PORT + 1)); bumped=1
    fi
    if grep -q ":${BACKEND_HOST_PORT}" "$UP_LOG"; then
      echo "[INFO] Port ${BACKEND_HOST_PORT} is busy — using $((BACKEND_HOST_PORT + 1)) for backend instead. Nothing else was stopped."
      BACKEND_HOST_PORT=$((BACKEND_HOST_PORT + 1)); bumped=1
    fi
    if grep -q ":${CHROMA_HOST_PORT}" "$UP_LOG"; then
      echo "[INFO] Port ${CHROMA_HOST_PORT} is busy — using $((CHROMA_HOST_PORT + 1)) for chromadb instead. Nothing else was stopped."
      CHROMA_HOST_PORT=$((CHROMA_HOST_PORT + 1)); bumped=1
    fi
    if [[ -z "$bumped" ]]; then
      echo "[INFO] A port is busy — adding one and retrying. Nothing else was stopped."
      FRONTEND_HOST_PORT=$((FRONTEND_HOST_PORT + 1))
      BACKEND_HOST_PORT=$((BACKEND_HOST_PORT + 1))
      CHROMA_HOST_PORT=$((CHROMA_HOST_PORT + 1))
    fi
    rm -f "$UP_LOG"
    continue
  fi
  rm -f "$UP_LOG"
  echo "[ERROR] PocketProSBA could not start. Read the Docker message above, then run ./start.sh again. No other app was stopped."
  exit 1
done

post_start
echo "[INFO] Inspect: $DOCKER_COMPOSE_CMD -f $COMPOSE_FILE ps"
