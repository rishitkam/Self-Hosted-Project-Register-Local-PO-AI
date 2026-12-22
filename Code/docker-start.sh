#!/bin/sh
# Start inside the container. The first start fills an empty register with the demo data.
set -e
# It is built in a folder of its own, so an interrupted first start leaves no half-filled register.
if [ ! -f /data/register.db ]; then
  new=$(mktemp -d /data/new.XXXXXX)
  REGISTER_DATA="$new" python manage.py demo
  mv "$new/DEMO" /data/
  mv "$new"/register.db* /data/
fi
# Ollama runs on the computer itself, not in the container. An address set by an admin is kept.
python - <<'PY'
import os
import sqlite3
with sqlite3.connect("/data/register.db") as conn:
    conn.execute("UPDATE settings SET value = ? WHERE key = 'ollama_url' AND value = 'http://127.0.0.1:11434'",
                 (os.environ.get("OLLAMA_URL", "http://host.docker.internal:11434"),))
PY
exec python manage.py serve --host 0.0.0.0 --allow-demo
