#!/usr/bin/env bash
# Launcher para o Normer — garante que o Streamlit roda no Python 3.12 do
# .venv local (e NÃO no Python 3.9 do sistema, que quebra o app).
set -euo pipefail

cd "$(dirname "$0")"

if [[ ! -x ".venv/bin/python" ]]; then
  echo "[run.sh] .venv não encontrado em $(pwd)/.venv" >&2
  echo "[run.sh] Crie com: python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt" >&2
  exit 1
fi

exec .venv/bin/python -m streamlit run app.py "$@"
