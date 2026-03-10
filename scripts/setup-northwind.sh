#!/usr/bin/env bash
set -euo pipefail

NORTHWIND_SQL="docker/northwind/northwind.sql"
NORTHWIND_URL="https://raw.githubusercontent.com/pthom/northwind_psql/master/northwind.sql"
COMPOSE_FILE="docker-compose-northwind.yml"

# ── colours ────────────────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; CYAN='\033[0;36m'; NC='\033[0m'
info()    { echo -e "${CYAN}[oda]${NC} $*"; }
success() { echo -e "${GREEN}[oda]${NC} $*"; }
warn()    { echo -e "${YELLOW}[oda]${NC} $*"; }
error()   { echo -e "${RED}[oda]${NC} $*" >&2; exit 1; }

# ── prerequisites ──────────────────────────────────────────────────────────────
command -v docker >/dev/null 2>&1 || error "docker is not installed or not on PATH"
docker compose version >/dev/null 2>&1 || error "docker compose (v2) is required"

# ── download northwind.sql if missing ──────────────────────────────────────────
if [[ -f "$NORTHWIND_SQL" ]]; then
  warn "northwind.sql already exists, skipping download"
else
  info "Downloading northwind.sql from pthom/northwind_psql ..."
  mkdir -p "$(dirname "$NORTHWIND_SQL")"
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL "$NORTHWIND_URL" -o "$NORTHWIND_SQL"
  elif command -v wget >/dev/null 2>&1; then
    wget -q "$NORTHWIND_URL" -O "$NORTHWIND_SQL"
  else
    error "curl or wget is required to download northwind.sql"
  fi
  success "Downloaded $NORTHWIND_SQL ($(wc -l < "$NORTHWIND_SQL") lines)"
fi

# ── spin up the container ──────────────────────────────────────────────────────
info "Starting Northwind PostgreSQL container ..."
docker compose -f "$COMPOSE_FILE" up -d --wait

success "Northwind is ready!"
echo
echo -e "  ${CYAN}Host:${NC}     localhost"
echo -e "  ${CYAN}Port:${NC}     5433"
echo -e "  ${CYAN}Database:${NC} northwind"
echo -e "  ${CYAN}User:${NC}     postgres"
echo -e "  ${CYAN}Password:${NC} postgres"
echo
echo -e "${YELLOW}Next steps:${NC}"
echo -e "  uv run oda connections add"
echo -e "    # name: northwind | dialect: postgresql | host: localhost"
echo -e "    # port: 5433      | database: northwind | user: postgres | password: postgres"
echo
echo -e "  uv run oda connect northwind"
echo -e "  uv run oda docs generate"
echo -e "  uv run oda query \"SELECT company_name, country FROM customers ORDER BY country LIMIT 10\""
echo
echo -e "${YELLOW}To stop:${NC}"
echo -e "  docker compose -f $COMPOSE_FILE down        # keep data"
echo -e "  docker compose -f $COMPOSE_FILE down -v     # wipe data"
