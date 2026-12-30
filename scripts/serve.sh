# A local Scout on an empty database, with the real model. Used to run Scout on your own computer, and by full_test.
#   sh scripts/serve.sh <postgres port> <database name> <web port> <files folder> <log file>
set -e
cd "$(dirname "$0")/.."
psql -q "postgresql://postgres@127.0.0.1:$1/postgres" -c "drop database if exists $2 with (force)" -c "create database $2"
(cd backend && OWNER_DATABASE_URL=postgresql://postgres@127.0.0.1:$1/$2 APP_DB_PASSWORD=test-app-password .venv/bin/python -m app.setup)
set -a; . ./.env; set +a
cd backend
DATABASE_URL=postgresql://scout_app:test-app-password@127.0.0.1:$1/$2 SESSION_SECRET=local FILES_DIR=$4 STATIC_DIR=../frontend/dist \
  nohup .venv/bin/uvicorn app.main:app --port $3 --no-access-log > $5 2>&1 &
echo $! > $5.pid
