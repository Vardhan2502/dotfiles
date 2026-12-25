#!/usr/bin/env python3
"""Tracks the song playing in Zen/Firefox and writes /tmp/lyrics/now.json"""
import bisect, colorsys, hashlib, json, os, re, shutil, subprocess, sys, threading, time, traceback
import urllib.parse, urllib.request

CACHE = "/tmp/lyrics"
NOW = CACHE + "/now.json"
NUDGE = CACHE + "/nudge"
UA = "eww-lyrics/1.0 (personal desktop widget)"
SEP = "\x1f"
DEFAULT_RGB = (117, 241, 250)
os.makedirs(CACHE, exist_ok=True)

# `lyrics.py nudge 0.5` shifts the lyrics 0.5 s ahead (use a negative number to go back)
if len(sys.argv) > 2 and sys.argv[1] == "nudge":
    with open(NUDGE, "a") as f:
        f.write(sys.argv[2] + "\n")
    sys.exit(0)

TS = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")
lock = threading.Lock()
st = {"key": None, "start": 0.0, "paused_at": None, "lyrics": [], "times": [],
      "cover": "", "bg": "", "rgb": DEFAULT_RGB, "lyr": "none", "title": "", "artist": ""}


def run(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=3).stdout.rstrip("\n")
    except Exception:
        return ""


def pick_player():
    best = ""
    for p in run("playerctl", "-l").splitlines():
        if not re.search(r"firefox|zen", p, re.I):
            continue
        if run("playerctl", "-p", p, "status") == "Playing":
            return p
        if not best:
            best = p
    return best


def read_meta(player):
    fmt = SEP.join(["{{status}}", "{{title}}", "{{artist}}", "{{mpris:artUrl}}"])
    parts = run("playerctl", "-p", player, "metadata", "--format", fmt).split(SEP)
    parts += [""] * (4 - len(parts))
    return parts[:4]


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
        if s > 0.08:                       # black-and-white covers stay white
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
        # tiny blurred copy scaled up to the screen, then darkened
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


def window(lyrics, i):
    get = lambda j: lyrics[j][1] if 0 <= j < len(lyrics) else ""
    w = [get(i + k) for k in (-2, -1, 0, 1, 2)]
    if not w[2]:
        w[2] = "♪"
    return w


player, meta, last_poll, last_out = "", ["", "", "", ""], 0.0, ""
n = 0

while True:
    try:
        now = time.time()

        if now - last_poll >= 0.5:
            last_poll = now
            if n % 20 == 0 or not player:
                player = pick_player()
            n += 1
            meta = read_meta(player) if player else ["", "", "", ""]
            if player and not meta[1]:
                player = ""
        status, title, artist, url = meta
        key = f"{title}|{artist}" if title else None

        with lock:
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

        if out != last_out:
            with open(NOW + ".tmp", "w") as f:
                f.write(out)
            os.replace(NOW + ".tmp", NOW)
            last_out = out
    except Exception:
        traceback.print_exc()
        time.sleep(1)
    time.sleep(0.25)