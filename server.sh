#!/usr/bin/env bash
# server.sh — manage MCP (7101) and API (7102) servers
#
# Usage:
#   ./server.sh start    — start both servers in the background
#   ./server.sh stop     — stop both servers
#   ./server.sh restart  — stop then start
#   ./server.sh status   — show running / stopped + PID
#   ./server.sh logs     — tail both log files (Ctrl-C to exit)
#   ./server.sh logs mcp — tail only the MCP log
#   ./server.sh logs api — tail only the API log

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

LOG_DIR="$SCRIPT_DIR/.logs"
MCP_LOG="$LOG_DIR/mcp.log"
API_LOG="$LOG_DIR/api.log"
MCP_PID="$LOG_DIR/mcp.pid"
API_PID="$LOG_DIR/api.pid"

MCP_PORT=7101
API_PORT=7102

mkdir -p "$LOG_DIR"

# ── helpers ────────────────────────────────────────────────────────────────

_pid_running() {
  local pid_file=$1
  [[ -f "$pid_file" ]] && kill -0 "$(cat "$pid_file")" 2>/dev/null
}

_start_server() {
  local name=$1 pid_file=$2 log_file=$3
  shift 3
  local cmd=("$@")

  if _pid_running "$pid_file"; then
    echo "  $name already running (pid $(cat "$pid_file"))"
    return
  fi

  : > "$log_file"  # truncate log on fresh start
  nohup "${cmd[@]}" >> "$log_file" 2>&1 &
  echo $! > "$pid_file"
  echo "  $name started (pid $!, log $log_file)"
}

_stop_server() {
  local name=$1 pid_file=$2

  if ! _pid_running "$pid_file"; then
    echo "  $name not running"
    rm -f "$pid_file"
    return
  fi

  local pid
  pid=$(cat "$pid_file")
  kill "$pid" 2>/dev/null && echo "  $name stopped (pid $pid)" || echo "  $name: kill failed"
  rm -f "$pid_file"
}

_status_server() {
  local name=$1 pid_file=$2 port=$3

  if _pid_running "$pid_file"; then
    echo "  ✓ $name  running   pid=$(cat "$pid_file")  port=$port"
  else
    echo "  ✗ $name  stopped   port=$port"
    rm -f "$pid_file"
  fi
}

_wait_ready() {
  local name=$1 url=$2
  local i=0
  printf "  waiting for $name"
  until curl -sf "$url" > /dev/null 2>&1; do
    printf "."
    sleep 0.5
    (( i++ ))
    if (( i > 30 )); then
      echo " timed out"
      return 1
    fi
  done
  echo " ready"
}

# ── commands ───────────────────────────────────────────────────────────────

cmd_start() {
  echo "Starting servers..."
  _start_server "MCP (7101)" "$MCP_PID" "$MCP_LOG" \
    uv run uvicorn src.mcp_server.main:app --port "$MCP_PORT" --host 0.0.0.0

  _start_server "API (7102)" "$API_PID" "$API_LOG" \
    uv run uvicorn src.api.main:app --port "$API_PORT" --host 0.0.0.0

  _wait_ready "MCP" "http://localhost:$MCP_PORT/health"
  _wait_ready "API" "http://localhost:$API_PORT/health"
  echo "Done. Run './server.sh status' to verify."
}

cmd_stop() {
  echo "Stopping servers..."
  _stop_server "MCP (7101)" "$MCP_PID"
  _stop_server "API (7102)" "$API_PID"
  echo "Done."
}

cmd_restart() {
  cmd_stop
  sleep 1
  cmd_start
}

cmd_status() {
  echo "Server status:"
  _status_server "MCP" "$MCP_PID" "$MCP_PORT"
  _status_server "API" "$API_PID" "$API_PORT"
}

cmd_logs() {
  local target="${1:-both}"
  case "$target" in
    mcp)  tail -f "$MCP_LOG" ;;
    api)  tail -f "$API_LOG" ;;
    both) tail -f "$MCP_LOG" "$API_LOG" ;;
    *)
      echo "Unknown target '$target'. Use: mcp | api | both"
      exit 1
      ;;
  esac
}

# ── dispatch ───────────────────────────────────────────────────────────────

case "${1:-}" in
  start)   cmd_start ;;
  stop)    cmd_stop ;;
  restart) cmd_restart ;;
  status)  cmd_status ;;
  logs)    cmd_logs "${2:-both}" ;;
  *)
    echo "Usage: $0 {start|stop|restart|status|logs [mcp|api|both]}"
    exit 1
    ;;
esac
