#!/bin/bash

set -euxo pipefail

# Keep the venv in sync with requirements.txt (e.g. aolib added in an update).
./venv/bin/python3 -m pip install -r requirements.txt --quiet

while [ true ]
do
	echo "Starting up server..."
	./venv/bin/python3 start_server.py
	echo "Server has shut down. Will restart in 2 seconds (use CTRL-C to cancel)"
	sleep 2
done
