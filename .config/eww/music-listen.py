#!/usr/bin/env python3
"""Event-driven MPRIS state listener for eww (replaces 5 polling music.sh defpolls)."""
import hashlib, json, os, re, signal, subprocess, sys, time, urllib.parse, urllib.request

FALLBACK_ART = os.path.expanduser("~/.local/share/icons/music.png")
SEP = "\x1f"
FMT = SEP.join([
    "{{playerInstance}}",
    "{{status}}",
    "{{title}}",
    "{{artist}}",
    "{{album}}",
    "{{mpris:artUrl}}",
])
PLAYER_RE = re.compile(r"firefox|zen", re.I)

players = {}
art_cache = {}
last_out = None
child = None
running = True

def handle_sig(_sig, _frame):
    global running
    running = False
    if child and child.poll() is None:
        child.terminate()

signal.signal(signal.SIGTERM, handle_sig)
signal.signal(signal.SIGINT, handle_sig)

def resolve_art(url: str) -> str:
    if not url:
        return FALLBACK_ART
    if url.startswith("file://"):
        path = urllib.parse.unquote(url[7:])
        return path if os.path.isfile(path) else FALLBACK_ART
    if url in art_cache and os.path.getsize(art_cache[url]) > 0 if os.path.exists(art_cache[url]) else False:
        return art_cache[url]
    h = hashlib.md5(url.encode("utf-8", "replace")).hexdigest()[:8]
    dest = f"/tmp/am-art-{h}.jpg"
    try:
        if not (os.path.exists(dest) and os.path.getsize(dest) > 0):
            req = urllib.request.Request(url, headers={"User-Agent": "eww-music/1.0"})
            with urllib.request.urlopen(req, timeout=8) as r:
                data = r.read()
            tmp = dest + ".tmp"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, dest)
        if os.path.exists(dest) and os.path.getsize(dest) > 0:
            art_cache[url] = dest
            return dest
    except Exception:
        pass
    return FALLBACK_ART

def pick_state():
    chosen = None
    for name, info in players.items():
        if not PLAYER_RE.search(name):
            continue
        if info["status"] == "Playing":
            chosen = info
            break
        if chosen is None and info["status"] and info["status"] != "Stopped":
            chosen = info
    if not chosen:
        return {
            "title": "Press play to start",
            "artist": "",
            "album": "",
            "art": FALLBACK_ART,
            "icon": "▶",
        }
    return {
        "title": chosen["title"] or "Press play to start",
        "artist": chosen["artist"],
        "album": chosen["album"],
        "art": resolve_art(chosen["art_url"]),
        "icon": "⏸" if chosen["status"] == "Playing" else "▶",
    }

def emit():
    global last_out
    out = json.dumps(pick_state(), ensure_ascii=False)
    if out != last_out:
        print(out, flush=True)
        last_out = out

emit()

while running:
    try:
        child = subprocess.Popen(
            ["playerctl", "-a", "-F", "metadata", "--format", FMT],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
        )
        for raw in child.stdout:
            if not running:
                break
            line = raw.rstrip("\n")
            if not line:
                continue
            parts = line.split(SEP)
            if len(parts) < 6:
                parts += [""] * (6 - len(parts))
            inst, status, title, artist, album, art_url = parts[:6]
            if not inst:
                continue
            if not status or status == "Stopped":
                players.pop(inst, None)
            else:
                players[inst] = {
                    "status": status,
                    "title": title,
                    "artist": artist,
                    "album": album,
                    "art_url": art_url,
                }
            emit()
    except Exception:
        pass
    finally:
        if child and child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=2)
            except Exception:
                child.kill()
        child = None
    if running:
        time.sleep(2.0)
