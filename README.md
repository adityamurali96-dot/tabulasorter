# PDF Table Extractor

Streamlit app that pulls tables out of text-based PDFs and exports them as Excel or CSV.

## Download

Click **Code → Download ZIP** on the GitHub repo page (or `git clone` it), then unzip it
somewhere convenient.

## Run on localhost

The app serves at **http://localhost:8501** on whichever machine you launch it on.

### macOS

1. Open Terminal in the unzipped folder and run once:
   ```bash
   chmod +x run_mac.command
   ```
2. Double-click `run_mac.command` (or run `./run_mac.command` from Terminal).
3. First launch installs Python dependencies into a local `.venv/` (takes a few minutes).
   Subsequent launches are instant.
4. Your browser opens at `http://localhost:8501`.

> If macOS Gatekeeper blocks the script, right-click → **Open** the first time.

### Windows

1. Double-click `run_windows.bat`.
2. First launch installs Python dependencies into a local `.venv\` (takes a few minutes).
3. Your browser opens at `http://localhost:8501`.

### Linux

```bash
chmod +x run_linux.sh
./run_linux.sh
```

## Requirements

- **Python 3.10+** — install from [python.org](https://www.python.org/downloads/).
  On macOS, `brew install python` also works.
- **Java 8+** *(optional)* — only needed for the **manual area override** feature
  (powered by `tabula-py`). Auto-detect via `pdfplumber` works without Java.
  - macOS: `brew install --cask temurin`
  - Windows: install Temurin from [adoptium.net](https://adoptium.net/)

## Stopping the app

Press `Ctrl+C` in the terminal window the launcher opened, or just close the window.

## Manual run

If you'd rather skip the launcher scripts:

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run Tabula_converter.py
```
