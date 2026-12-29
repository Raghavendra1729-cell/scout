#!/bin/sh
# Copies the app to /srv/scout on the VM and starts it. Touches nothing else there.
# Usage: SCOUT_SSH="ssh user@host" sh deploy/deploy.sh
set -eu
: "${SCOUT_SSH:?set SCOUT_SSH to the ssh command for the VM}"
cd "$(dirname "$0")/.."

# Only files git knows about or would track, so .env, .venv and node_modules are never sent.
# The server's own /srv/scout/.env is left as it is.
git ls-files -co --exclude-standard -- backend frontend deploy Dockerfile .dockerignore compose.yml |
  COPYFILE_DISABLE=1 tar --no-xattrs -czf - -T - |
  $SCOUT_SSH 'set -e; cd /srv/scout; rm -rf backend frontend deploy; tar -xzf -'

$SCOUT_SSH 'cd /srv/scout && sh deploy/make-env.sh && docker compose up -d --build --wait'
