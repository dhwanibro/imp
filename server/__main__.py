"""python -m server [--csv FILE] [--demo] [--msp-file FILE] [--port 8000]"""
import argparse
import webbrowser

import uvicorn

from .app import app, load_data


def main():
    ap = argparse.ArgumentParser(description="KrishiSetu dashboard server")
    ap.add_argument("--csv", help="local dataset CSV instead of the Kaggle download")
    ap.add_argument("--demo", action="store_true", help="use synthetic demo data (no download)")
    ap.add_argument("--msp-file", help="MSP datasheet (default: 'IMP MSP Datasheet.xlsx')")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    print("Loading data (first run downloads the Kaggle dataset)...")
    load_data(a.csv, a.demo, a.msp_file)
    url = f"http://{a.host}:{a.port}"
    print(f"\nKrishiSetu dashboard: {url}\n")
    if not a.no_browser:
        webbrowser.open(url)
    uvicorn.run(app, host=a.host, port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
