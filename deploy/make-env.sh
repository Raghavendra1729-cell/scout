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
add SESSION_SECRET "$(openssl rand -hex 32)"      # signs the login cookie

# Yours to fill in on the server. Avoid the $ character: Docker Compose would read it as a variable.
add MANAGER_PASSCODE ""
add LLM_BASE_URL "https://router.huggingface.co/v1"
add LLM_MODEL "deepseek-ai/DeepSeek-V4.1-Flash-1214:together"
add LLM_API_KEY ""
