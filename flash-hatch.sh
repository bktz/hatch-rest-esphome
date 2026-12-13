#!/bin/sh
# Hatch installer for Mac and Linux. Run it from a terminal:  sh flash-hatch.sh
# The first run makes a Python environment beside this file (.venv-flasher) with the Bluetooth library in it.
# Then the installer finds this computer's address, fetches the firmware and opens its page by itself.
# Another address of this computer:  sh flash-hatch.sh 192.168.1.20   (anything with a dash goes on as it is)
set -e
cd "$(dirname "$0")"

if [ ! -f flasher/server.py ]; then
  echo "flasher/server.py is not beside this file: unpack the whole download and run this from there." >&2
  exit 1
fi

ENV=.venv-flasher
if [ ! -x "$ENV/bin/python" ]; then
  PY=""
  for candidate in python3 python3.14 python3.13 python3.12 python3.11 python3.10; do
    if command -v "$candidate" >/dev/null 2>&1 &&
       "$candidate" -c 'import sys; raise SystemExit(sys.version_info < (3, 10))' 2>/dev/null; then
      PY="$candidate"
      break
    fi
  done
  if [ -z "$PY" ]; then
    echo "Python 3.10 or newer was not found." >&2
    echo "Mac: install it from python.org or with 'brew install python'. Linux: your distribution's python3." >&2
    exit 1
  fi
  echo "Setting up Python for the installer, first run only..."
  if ! "$PY" -m venv "$ENV"; then
    rm -rf "$ENV"
    echo "Python could not make its environment. Debian and Ubuntu: sudo apt install python3-venv" >&2
    exit 1
  fi
  if ! "$ENV/bin/python" -m pip install -q --disable-pip-version-check -r flasher/requirements.txt; then
    rm -rf "$ENV"
    echo "The Bluetooth library could not be installed. Check the internet connection and run this again." >&2
    exit 1
  fi
fi

case "${1:-}" in
  ""|-*) ;;
  *) set -- --advertise "$@" ;;
esac
echo "Ctrl+C stops the installer."
exec "$ENV/bin/python" -u flasher/server.py "$@"
