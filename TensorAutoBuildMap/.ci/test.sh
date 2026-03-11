#!/usr/bin/env bash
set -euo pipefail

if [ -f requirements.txt ]; then
    pip install -r requirements.txt
fi

python -m unittest test_upload_postprocessed_rtk_to_s3 -v
