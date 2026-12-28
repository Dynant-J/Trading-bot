#!/usr/bin/env python3
"""
Start the mobile-friendly web dashboard.

Usage:
  python run_web.py              # http://0.0.0.0:8000
  python run_web.py --port 8080

On iPhone:
  1. Zorg dat je iPhone op hetzelfde WiFi-netwerk zit als deze computer.
  2. Open Safari en ga naar http://<IP-van-deze-computer>:8000
  3. Optioneel: "Zet op beginscherm" voor app-achtig gevoel.
"""

from __future__ import annotations

import argparse
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


def get_local_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true")
    args = parser.parse_args()

    local_ip = get_local_ip()
    print()
    print("=" * 50)
    print("  Autonomous AI Trading Lab – Web Dashboard")
    print("  PAPER TRADING ONLY")
    print("=" * 50)
    print()
    print(f"  Lokaal:   http://127.0.0.1:{args.port}")
    print(f"  iPhone:   http://{local_ip}:{args.port}")
    print()
    print("  Open de iPhone-URL in Safari.")
    print("  Tip: Deel → Zet op beginscherm voor app-icoon.")
    print()
    print("  Ctrl+C om te stoppen.")
    print("=" * 50)
    print()

    import uvicorn
    uvicorn.run(
        "src.web.app:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_level="info",
    )


if __name__ == "__main__":
    main()
