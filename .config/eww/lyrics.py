#!/usr/bin/env python3
"""Tracks the song playing in Zen/Firefox and writes /tmp/lyrics/now.json (event-driven)."""
import bisect, colorsys, hashlib, json, os, re, shutil, signal, subprocess, sys, threading, time, traceback
import urllib.parse, urllib.request

CACHE = "/tmp/lyrics"
NOW = CACHE + "/now.json"
NUDGE = CACHE + "/nudge"
UA = "eww-lyrics/1.0 (personal desktop widget)"
SEP = "\x1f"
DEFAULT_RGB = (117, 241, 250)
PLAYER_RE = re.compile(r"firefox|zen", re.I)
os.makedirs(CACHE, exist_ok=True)

# `lyrics.py nudge 0.5` shifts the lyrics 0.5 s ahead (use a negative number to go back)
if len(sys.argv) > 2 and sys.argv[1] == "nudge":
    with open(NUDGE, "a") as f:
        f.write(sys.argv[2] + "\n")
    sys.exit(0)

TS = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")
lock = threading.Lock()
wake = threading.Event()
running = True
pctl_child = None
players = {}
st = {"key": None, "start": 0.0, "paused_at": None, "lyrics": [], "times": [],
      "cover": "", "bg": "", "rgb": DEFAULT_RGB, "lyr": "none", "title": "", "artist": ""}


def handle_sig(_sig, _frame):
    global running
    running = False
    wake.set()
    if pctl_child and pctl_child.poll() is None:
        pctl_child.terminate()


signal.signal(signal.SIGTERM, handle_sig)
signal.signal(signal.SIGINT, handle_sig)


def player_watcher():
    global pctl_child
    fmt = SEP.join(["{{playerInstance}}", "{{status}}", "{{title}}", "{{artist}}", "{{mpris:artUrl}}"])
    while running:
        try:
            pctl_child = subprocess.Popen(
                ["playerctl", "-a", "-F", "metadata", "--format", fmt],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1,
            )
            for raw in pctl_child.stdout:
                if not running:
                    break
                line = raw.rstrip("\n")
                if not line:
                    continue
                parts = line.split(SEP)
                parts += [""] * (5 - len(parts))
                inst, status, title, artist, url = parts[:5]
                if not inst:
                    continue
                with lock:
                    if not status or status == "Stopped" or not title:
                        players.pop(inst, None)
                    else:
                        players[inst] = (status, title, artist, url)
                wake.set()
        except Exception:
            pass
        finally:
            if pctl_child and pctl_child.poll() is None:
                pctl_child.terminate()
                try:
                    pctl_child.wait(timeout=2)
                except Exception:
                    pctl_child.kill()
            pctl_child = None
        if running:
            time.sleep(2.0)


def current_meta():
    chosen = None
    for name, info in players.items():
        if not PLAYER_RE.search(name):
            continue
        if info[0] == "Playing":
            return list(info)
        if chosen is None:
            chosen = list(info)
    return chosen if chosen else ["", "", "", ""]


def parse_lrc(text):
    out = []
    for line in text.splitlines():
        stamps = TS.findall(line)
        if not stamps:
            continue
        words = TS.sub("", line).strip()
        for m, s in stamps:
            out.append((int(m) * 60 + float(s), words))
    out.sort(key=lambda x: x[0])
    return out


def http_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.load(r)


def clean(title):
    return re.sub(r"\s*[\(\[].*?[\)\]]", "", title).strip()


def fetch_lyrics(title, artist):
    first = re.split(r",|&| feat\.? ", artist)[0].strip()
    for t, a in [(title, artist), (clean(title), first)]:
        if not t:
            continue
        params = {"track_name": t}
        if a:
            params["artist_name"] = a
        try:
            results = http_json("https://lrclib.net/api/search?" + urllib.parse.urlencode(params))
        except Exception:
            continue
        for item in results:
            if item.get("syncedLyrics"):
                return parse_lrc(item["syncedLyrics"])
    return []


def accent_of(cover):
    """Average color of the cover, brightened so it glows on a dark background."""
    if not cover:
        return DEFAULT_RGB
    try:
        out = subprocess.run(["magick", cover, "-resize", "1x1!", "-depth", "8", "txt:-"],
                             capture_output=True, text=True, timeout=10).stdout
        m = re.search(r"srgb\((\d+),(\d+),(\d+)", out)
        if m:
            r, g, b = (int(x) / 255 for x in m.groups())
        else:
            g1 = re.search(r"gray\((\d+)", out)
            if not g1:
                return DEFAULT_RGB
            r = g = b = int(g1.group(1)) / 255
        h, s, v = colorsys.rgb_to_hsv(r, g, b)
        if s > 0.08:
            s = min(1.0, s * 1.3 + 0.1)
        v = max(v, 0.85)
        r, g, b = colorsys.hsv_to_rgb(h, s, v)
        return (int(r * 255), int(g * 255), int(b * 255))
    except Exception:
        return DEFAULT_RGB


def prepare_cover(url, key):
    h = hashlib.md5(key.encode()).hexdigest()[:10]
    cover = f"{CACHE}/cover-{h}.jpg"
    bg = f"{CACHE}/bg-{h}.jpg"
    if os.path.exists(bg):
        return cover, bg
    try:
        if url.startswith("file://"):
            shutil.copyfile(urllib.parse.unquote(url[7:]), cover)
        elif url.startswith("http"):
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=8) as r, open(cover, "wb") as f:
                f.write(r.read())
        else:
            return "", ""
    except Exception:
        return "", ""
    try:
        subprocess.run(["magick", cover, "-resize", "96x96^", "-blur", "0x3",
                        "-resize", "1920x1080^", "-gravity", "center", "-extent", "1920x1080",
                        "-fill", "black", "-colorize", "40%", bg], timeout=20, check=True)
    except Exception:
        return cover, cover
    return cover, bg


def load(key, title, artist, url):
    cover, bg = prepare_cover(url, key)
    rgb = accent_of(cover)
    with lock:
        if st["key"] == key:
            st["cover"], st["bg"], st["rgb"] = cover, bg, rgb
    lyrics = fetch_lyrics(title, artist)
    with lock:
        if st["key"] == key:
            st["lyrics"] = lyrics
            st["times"] = [t for t, _ in lyrics]
            st["lyr"] = "ready" if lyrics else "none"
    wake.set()


def window(lyrics, i):
    get = lambda j: lyrics[j][1] if 0 <= j < len(lyrics) else ""
    w = [get(i + k) for k in (-2, -1, 0, 1, 2)]
    if not w[2]:
        w[2] = "♪"
    return w


threading.Thread(target=player_watcher, daemon=True).start()
last_out = ""

while running:
    need_tick = False
    try:
        now = time.time()
        with lock:
            status, title, artist, url = current_meta()
            key = f"{title}|{artist}" if title else None

            if key != st["key"]:
                st.update(key=key, start=now, paused_at=None, lyrics=[], times=[],
                          cover="", bg="", rgb=DEFAULT_RGB, lyr="loading" if key else "none",
                          title=title, artist=artist)
                if key:
                    threading.Thread(target=load, args=(key, title, artist, url), daemon=True).start()

            if status == "Paused" and st["paused_at"] is None:
                st["paused_at"] = now
            elif status == "Playing" and st["paused_at"] is not None:
                st["start"] += now - st["paused_at"]
                st["paused_at"] = None

            try:
                with open(NUDGE) as f:
                    shift = sum(float(x) for x in f.read().split())
                os.remove(NUDGE)
                st["start"] -= shift
            except Exception:
                pass

            pos = (st["paused_at"] or now) - st["start"]
            lyrics, times = st["lyrics"], st["times"]

            if not key:
                msg = ["", "", "Nothing playing", "", ""]
            elif st["lyr"] == "loading":
                msg = ["", "", "Loading lyrics…", "", ""]
            elif st["lyr"] == "none":
                msg = ["", "", "No synced lyrics found", "", ""]
            else:
                msg = None

            if msg:
                even = odd = msg
                sel = 0
            else:
                i = bisect.bisect_right(times, pos) - 1
                cur, prev = window(lyrics, i), window(lyrics, i - 1)
                sel = i % 2
                sets = {sel: cur, 1 - sel: prev}
                even, odd = sets[0], sets[1]

            r, g, b = st["rgb"]
            data = {"playing": status == "Playing", "title": st["title"], "artist": st["artist"],
                    "cover": st["cover"], "bg": st["bg"], "sel": sel,
                    "rgb": f"{r},{g},{b}"}
            for k in range(5):
                data[f"e{k}"] = even[k]
                data[f"o{k}"] = odd[k]
            out = json.dumps(data, ensure_ascii=False)
            need_tick = (status == "Playing" and st["lyr"] == "ready")

        if out != last_out:
            with open(NOW + ".tmp", "w", encoding="utf-8") as f:
                f.write(out)
            os.replace(NOW + ".tmp", NOW)
            last_out = out
    except Exception:
        traceback.print_exc()
        time.sleep(1)
    wake.wait(timeout=0.25 if need_tick else 1.0)
    wake.clear()
