#!/usr/bin/env python3
"""Zero-fork watcher for /tmp/lyrics/now.json (replaces 250ms cat defpoll)."""
import os, signal, sys, time

PATH = "/tmp/lyrics/now.json"
DEFAULT = '{"sel":0}'
running = True

def handle_sig(_sig, _frame):
    global running
    running = False

signal.signal(signal.SIGTERM, handle_sig)
signal.signal(signal.SIGINT, handle_sig)

last_mtime = None
last_text = None

while running:
    try:
        st = os.stat(PATH)
        if st.st_mtime_ns != last_mtime:
            with open(PATH, "r", encoding="utf-8", errors="replace") as f:
                text = f.read().strip() or DEFAULT
            last_mtime = st.st_mtime_ns
            if text != last_text:
                print(text, flush=True)
                last_text = text
    except FileNotFoundError:
        last_mtime = None
        if last_text != DEFAULT:
            print(DEFAULT, flush=True)
            last_text = DEFAULT
    except Exception:
        pass
    time.sleep(0.25)
