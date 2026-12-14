#!/usr/bin/env bash
# Jalankan Modjack. Pemakaian:
#   ./run.sh            mulai server (aman dijalankan dua kali)
#   ./run.sh restart    hentikan lalu mulai ulang
#   ./run.sh stop       hentikan server
set -euo pipefail
cd "$(dirname "$0")"

case "${1:-}" in
  stop)
    exec ./stop.sh
    ;;
  restart)
    ./stop.sh || true
    sleep 1
    ;;
  "")
    ;;
  *)
    echo "Perintah tidak dikenal: $1"
    echo "Gunakan: ./run.sh | ./run.sh restart | ./run.sh stop"
    exit 2
    ;;
esac

exec python3 app.py
