#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
    echo "Python 3 is not installed. Install it via your package manager."
    exit 1
fi

if [ ! -d ".venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate

echo "Installing dependencies (first run may take a few minutes)..."
python -m pip install --upgrade pip >/dev/null
python -m pip install -r requirements.txt

echo
echo "PDF Table Extractor is starting at http://localhost:8501"
echo "Press Ctrl+C to stop."
echo

streamlit run Tabula_converter.py --server.port 8501 --server.address localhost
