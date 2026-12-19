#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

echo "Running tests..."
python3 -m unittest discover -s tests -v
echo
echo "Running checker examples..."
python3 -m grounded_or_not demo
echo
echo "Running copilot eval..."
python3 eval/run_eval.py
