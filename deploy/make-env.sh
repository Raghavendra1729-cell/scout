#!/bin/sh
# Runs on the VM, in /srv/scout. Adds whatever is missing to .env and never changes or prints what is there.
set -eu
umask 077
touch .env

add() { # name, value
  grep -q "^$1=" .env || printf '%s=%s\n' "$1" "$2" >> .env
}

add POSTGRES_PASSWORD "$(openssl rand -hex 24)"   # database owner, used only by scout-setup
add APP_DB_PASSWORD "$(openssl rand -hex 24)"     # restricted user the app runs as
