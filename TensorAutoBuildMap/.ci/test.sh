#!/usr/bin/env bash
set -euo pipefail

if [ -f requirements.txt ]; then
    pip install -r requirements.txt
fi

python -m unittest discover -s test -t . -v
