#!/bin/sh
# Survival LLM's launcher on Linux (build.sh puts it in the download as "survival-llm"): starts the app with the
# Python that comes with it. Opened from the applications menu there is no terminal, so what it prints goes to a log.
here="$(dirname "$(readlink -f "$0")")"
unset PYTHONHOME PYTHONPATH
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
if [ ! -t 1 ]; then
  settings="${SURVIVAL_LLM_APP_DIR:-$HOME/.survival-llm}"
  mkdir -p "$settings" && exec >> "$settings/app.log" 2>&1
fi
exec "$here/python/bin/python3" -s "$here/app/app/server.py" "$@"
