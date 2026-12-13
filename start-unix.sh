#!/bin/bash

set -euxo pipefail

# Reinstall dependencies only when requirements.txt changes (hash stamp).
STAMP=".requirements.md5"
CURRENT=$(md5sum requirements.txt | cut -d' ' -f1)
if [ ! -f "$STAMP" ] || [ "$(cat "$STAMP")" != "$CURRENT" ]; then
	echo "Installing dependencies..."
	./venv/bin/python3 -m pip install -r requirements.txt --quiet
	echo "$CURRENT" > "$STAMP"
fi

while [ true ]
do
	echo "Starting up server..."
	./venv/bin/python3 start_server.py
	echo "Server has shut down. Will restart in 2 seconds (use CTRL-C to cancel)"
	sleep 2
done
