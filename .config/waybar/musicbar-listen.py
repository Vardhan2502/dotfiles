#!/usr/bin/env python3
"""Event-driven MPRIS listener for Waybar music pill & buttons (0 forks/s)."""
import json, os, re, select, signal, subprocess, sys, time

WIDTH = 26
SEP = "   ·   "
SEP_CHAR = "\x1f"
FMT = SEP_CHAR.join(["{{playerInstance}}", "{{status}}", "{{title}}", "{{artist}}"])
PLAYER_RE = re.compile(r"firefox|zen", re.I)
RT = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
STATE_FILE = os.path.join(RT, "waybar-music.json")

running = True
child = None

def handle_sig(_sig, _frame):
    global running
    running = False
    if child and child.poll() is None:
        child.terminate()

signal.signal(signal.SIGTERM, handle_sig)
signal.signal(signal.SIGINT, handle_sig)

def write_state(status: str, active: bool):
    payload = json.dumps({"active": active, "status": status})
    tmp = STATE_FILE + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(payload)
        os.replace(tmp, STATE_FILE)
    except Exception:
        pass

def pick_player(players):
    chosen = None
    for name, info in players.items():
        if not PLAYER_RE.search(name):
            continue
        if info["status"] == "Playing":
            return info
        if chosen is None and info["status"] and info["status"] != "Stopped":
            chosen = info
    return chosen

def run_title():
    global child
    players = {}
    text = ""
    status = ""
    active = False
    pos = 0
    last_printed = None
    last_state = None

    def update_output(force_state=False):
        nonlocal last_printed, last_state
        st_tuple = (active, status)
        if force_state or st_tuple != last_state:
            write_state(status, active)
            last_state = st_tuple
        if not active or not text:
            out = "Press play to start"
        elif len(text) <= WIDTH:
            out = text
        else:
            loop = text + SEP + text
            out = loop[pos:pos + WIDTH]
        if out != last_printed:
            print(out, flush=True)
            last_printed = out

    update_output(force_state=True)

    while running:
        try:
            child = subprocess.Popen(
                ["playerctl", "-a", "-F", "metadata", "--format", FMT],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                bufsize=1,
            )
            fd = child.stdout.fileno()
            while running:
                should_scroll = active and status == "Playing" and len(text) > WIDTH
                timeout = 0.25 if should_scroll else None
                r, _, _ = select.select([fd], [], [], timeout)
                if not running:
                    break
                if r:
                    raw = child.stdout.readline()
                    if not raw:
                        break
                    line = raw.rstrip("\n")
                    if not line:
                        continue
                    parts = line.split(SEP_CHAR)
                    if len(parts) < 4:
                        parts += [""] * (4 - len(parts))
                    inst, st, title, artist = parts[:4]
                    if not inst:
                        continue
                    if not st or st == "Stopped" or not title:
                        players.pop(inst, None)
                    else:
                        players[inst] = {"status": st, "title": title, "artist": artist}
                    chosen = pick_player(players)
                    if chosen:
                        new_status = chosen["status"]
                        new_text = f"{chosen['title']} - {chosen['artist']}" if chosen["artist"] else chosen["title"]
                        new_active = True
                    else:
                        new_status = ""
                        new_text = ""
                        new_active = False
                    if new_text != text:
                        text = new_text
                        pos = 0
                    status = new_status
                    active = new_active
                    update_output()
                elif should_scroll:
                    pos = (pos + 1) % (len(text) + len(SEP))
                    update_output()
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

def _open_state_inotify():
    """Return an inotify fd watching STATE_FILE's parent dir, or None on fallback."""
    try:
        import ctypes
        libc = ctypes.CDLL("libc.so.6", use_errno=True)
        fd = libc.inotify_init1(0x80000 | 0x800)  # IN_CLOEXEC | IN_NONBLOCK
        if fd < 0:
            return None
        # IN_CLOSE_WRITE | IN_MOVED_TO | IN_CREATE | IN_DELETE
        mask = 0x00000008 | 0x00000080 | 0x00000100 | 0x00000200
        wd = libc.inotify_add_watch(fd, RT.encode("utf-8"), mask)
        if wd < 0:
            os.close(fd)
            return None
        return fd
    except Exception:
        return None


def run_btn(which: str):
    last_mtime = None
    last_out = None
    state_name = os.path.basename(STATE_FILE).encode("utf-8")

    def emit_current():
        nonlocal last_mtime, last_out
        try:
            st = os.stat(STATE_FILE)
            if st.st_mtime_ns != last_mtime:
                with open(STATE_FILE, "r", encoding="utf-8") as f:
                    d = json.load(f)
                last_mtime = st.st_mtime_ns
                if not d.get("active"):
                    out = ""
                elif which == "prev":
                    out = "\uf048"
                elif which == "next":
                    out = "\uf051"
                elif which == "play":
                    out = "\uf04c" if d.get("status") == "Playing" else "\uf04b"
                else:
                    out = ""
                if out != last_out:
                    print(out, flush=True)
                    last_out = out
        except FileNotFoundError:
            last_mtime = None
            if last_out != "":
                print("", flush=True)
                last_out = ""
        except Exception:
            pass

    emit_current()
    infd = _open_state_inotify()
    try:
        while running:
            if infd is None:
                time.sleep(1.0)
                emit_current()
                continue
            try:
                r, _, _ = select.select([infd], [], [], 2.0)
            except (OSError, ValueError):
                break
            if not running:
                break
            if r:
                try:
                    buf = os.read(infd, 4096)
                except BlockingIOError:
                    continue
                except OSError:
                    break
                if state_name in buf:
                    emit_current()
    finally:
        if infd is not None:
            try:
                os.close(infd)
            except OSError:
                pass

if len(sys.argv) >= 2 and sys.argv[1] == "title":
    run_title()
elif len(sys.argv) >= 3 and sys.argv[1] == "btn":
    run_btn(sys.argv[2])
