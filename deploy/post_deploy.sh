#!/usr/bin/env bash
# Runs ON THE SERVER after every push from the laptop (git post-receive hook).
# Rebuilds only what changed, installs/updates the services, restarts them.
set -euo pipefail
APP="$(cd "$(dirname "$0")/.." && pwd)"
cd "$APP"
export PATH=/opt/node/bin:$PATH
STATE="$APP/.deploy_state"; mkdir -p "$STATE" data db download
sha() { sha256sum "$1" 2>/dev/null | cut -d' ' -f1; }
changed() { [ "$(sha "$1")" != "$(cat "$STATE/$(basename "$1").sha" 2>/dev/null)" ]; }
mark() { sha "$1" > "$STATE/$(basename "$1").sha"; }

hm=$(date +%H%M); dow=$(date +%u)
if [ "$dow" -le 5 ] && [ "$hm" -ge 0915 ] && [ "$hm" -le 1530 ]; then
  echo "NOTE: market hours — the restart pauses recording for ~30 s."
fi

echo "== Python packages"
[ -x .venv/bin/python ] || python3 -m venv .venv
if changed deploy/requirements-server.txt; then
  .venv/bin/pip install -q --upgrade pip
  .venv/bin/pip install -q -r deploy/requirements-server.txt
  mark deploy/requirements-server.txt
fi

echo "== dashboard"
WEB=1
if [ -n "${OLD:-}" ] && [ "${OLD}" != "0000000000000000000000000000000000000000" ] && [ -f .next/standalone/server.js ]; then
  if ! git --git-dir="$HOME/nifty.git" diff --name-only "$OLD" "$NEW" \
      | grep -qE '^(src/|public/|package(-lock)?\.json|next\.config|tailwind|postcss|tsconfig|components\.json|prisma/)'; then
    WEB=0; echo "   unchanged — not rebuilt"
  fi
fi
if [ "$WEB" = 1 ]; then
  if changed package-lock.json || [ ! -d node_modules ]; then
    npm ci --no-audit --no-fund
    mark package-lock.json
  fi
  NEXT_TELEMETRY_DISABLED=1 npx next build
  cp -r .next/static .next/standalone/.next/
  [ -d public ] && cp -r public .next/standalone/
fi

echo "== services"
for s in nifty-ml nifty-web; do
  sed -e "s#__USER__#$USER#g" -e "s#__APP__#$APP#g" -e "s#__NODE__#/opt/node/bin/node#g" "deploy/$s.service" > "/tmp/$s.service"
  if ! cmp -s "/tmp/$s.service" "/etc/systemd/system/$s.service"; then
    sudo cp "/tmp/$s.service" "/etc/systemd/system/$s.service"
    sudo systemctl daemon-reload
    sudo systemctl enable -q "$s"
  fi
done
sudo systemctl restart nifty-ml
if [ "$WEB" = 1 ]; then sudo systemctl restart nifty-web; fi
[ -f .env ] || echo "WARNING: $APP/.env is missing — copy it from the laptop (see docs/ORACLE_DEPLOY.md step 5)."
echo "Deployed $(git --git-dir="$HOME/nifty.git" rev-parse --short main) at $(date '+%Y-%m-%d %H:%M:%S %Z')"
