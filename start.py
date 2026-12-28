#!/usr/bin/env python3
"""Start Familiar and open it in the browser. Leave this window open."""

from __future__ import annotations

from pathlib import Path
import socket
import subprocess
import sys
import time
import webbrowser

ROOT = Path(__file__).resolve().parent
HOST, PORT = "127.0.0.1", 8765
URL = f"http://{HOST}:{PORT}"


def port_open() -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.3)
        return sock.connect_ex((HOST, PORT)) == 0


def ensure_requests() -> None:
    try:
        import requests  # noqa: F401
    except ImportError:
        print("Installing the one Python package Familiar needs…")
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "-r", str(ROOT / "requirements.txt")]
        )


def wait_until_up(seconds: float = 8) -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        if port_open():
            return True
        time.sleep(0.1)
    return False


def main() -> int:
    try:
        ensure_requests()
    except (subprocess.CalledProcessError, OSError) as err:
        print("Familiar could not install its Python package.")
        print(err)
        return 1

    if port_open():
        print("Familiar is already running.")
        webbrowser.open(URL)
        return 0

    proc = subprocess.Popen([sys.executable, str(ROOT / "server" / "app.py")], cwd=ROOT)
    if not wait_until_up():
        print("Familiar did not start.")
        proc.terminate()
        return 1

    webbrowser.open(URL)
    print("Familiar is open in your browser.")
    print("Leave this window open. Close it to stop Familiar.")
    try:
        return proc.wait()
    except KeyboardInterrupt:
        proc.terminate()
        return 0


if __name__ == "__main__":
    sys.exit(main())
