#!/usr/bin/env bash
# Hentikan server Modjack yang berjalan dari direktori ini.
set -euo pipefail
cd "$(dirname "$0")"
here="$(pwd)"
found=0

for pid in $(ps -eo pid,args | awk '$2 == "python3" && $3 == "app.py" {print $1}'); do
  cwd="$(readlink -f "/proc/$pid/cwd" 2>/dev/null || true)"
  if [ "$cwd" = "$here" ]; then
    if kill "$pid" 2>/dev/null; then
      echo "Modjack dihentikan (PID $pid)."
      found=1
    fi
  fi
done

if [ "$found" -eq 0 ]; then
  echo "Tidak ada server Modjack yang berjalan dari direktori ini."
fi
