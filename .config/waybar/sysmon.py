#!/usr/bin/env python3
"""Zero-fork system telemetry collector for Waybar pill and live Cairo dropdown.

Usage:
  sysmon.py --waybar   Stream Waybar JSON continuously (3s interval, 0 forks/s)
  sysmon.py --json     Print one snapshot + history as JSON
"""

import glob
import json
import os
import signal
import sys
import threading
import time

RT_DIR = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
HISTORY_FILE = os.path.join(RT_DIR, "waybar-sysmon.json")
HISTORY_LEN = 60
SPARK_CHARS = "▁▂▃▄▅▆▇█"
SPARK_PILL_LEN = 4

# Theme-aligned Pango colors for the frosted lavender pill
COL_ICON = "#35325C"      # indigo-deep
COL_BLUE = "#2B5DA3"      # powder-blue-deep
COL_PEACH = "#B85F3C"     # warm deep peach (readable on lavender)
COL_DANGER = "#C95B63"    # danger

running = True
_stop_event = threading.Event()


def _handle_sig(_sig, _frame):
    global running
    running = False
    _stop_event.set()


def _read_text(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return None


def _read_int(path):
    val = _read_text(path)
    if val is None:
        return None
    try:
        return int(val)
    except ValueError:
        return None


def _find_hwmon_temps():
    cpu_paths = []
    nvme_path = None
    for hw in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
        name = (_read_text(os.path.join(hw, "name")) or "").lower()
        if name in ("coretemp", "k10temp", "zenpower"):
            for inp in sorted(glob.glob(os.path.join(hw, "temp*_input"))):
                lbl_path = inp.replace("_input", "_label")
                lbl = (_read_text(lbl_path) or "").lower()
                if "package" in lbl or "tctl" in lbl or "tdie" in lbl:
                    cpu_paths.insert(0, inp)
                else:
                    cpu_paths.append(inp)
        elif name == "nvme" and nvme_path is None:
            for inp in sorted(glob.glob(os.path.join(hw, "temp*_input"))):
                lbl_path = inp.replace("_input", "_label")
                lbl = (_read_text(lbl_path) or "").lower()
                if "composite" in lbl or nvme_path is None:
                    nvme_path = inp
                    if "composite" in lbl:
                        break
    if not cpu_paths:
        for tz in sorted(glob.glob("/sys/class/thermal/thermal_zone*")):
            ztype = (_read_text(os.path.join(tz, "type")) or "").lower()
            tpath = os.path.join(tz, "temp")
            if "x86_pkg_temp" in ztype:
                cpu_paths.insert(0, tpath)
            elif "cpu" in ztype or "acpitz" in ztype:
                cpu_paths.append(tpath)
    return (cpu_paths[0] if cpu_paths else None), nvme_path


def _find_igpu_paths():
    for base in (
        "/sys/class/drm/card1/gt/gt0",
        "/sys/class/drm/card0/gt/gt0",
    ):
        if os.path.isdir(base):
            return {
                "act": os.path.join(base, "rps_act_freq_mhz"),
                "max": os.path.join(base, "rps_max_freq_mhz"),
                "rc6": os.path.join(base, "rc6_residency_ms"),
            }
    return {}


def _usage_color(pct):
    if pct >= 85:
        return COL_DANGER
    if pct >= 60:
        return COL_PEACH
    return COL_BLUE


def sparkline(values, length=SPARK_PILL_LEN, max_val=100.0):
    if not values:
        return SPARK_CHARS[0] * length
    tail = list(values[-length:])
    if len(tail) < length:
        tail = [0.0] * (length - len(tail)) + tail
    hi = max(max_val, 1.0)
    out = []
    for v in tail:
        ratio = max(0.0, min(1.0, float(v) / hi))
        idx = int(round(ratio * (len(SPARK_CHARS) - 1)))
        out.append(SPARK_CHARS[idx])
    return "".join(out)


def fmt_rate(kbps):
    if kbps >= 1024.0:
        return f"{kbps / 1024.0:.1f} MB/s"
    if kbps >= 10.0:
        return f"{kbps:.0f} KB/s"
    return f"{kbps:.1f} KB/s"


def fmt_uptime(seconds):
    secs = int(max(0, seconds))
    days, rem = divmod(secs, 86400)
    hours, rem = divmod(rem, 3600)
    mins, _ = divmod(rem, 60)
    if days > 0:
        return f"{days}d {hours}h"
    if hours > 0:
        return f"{hours}h {mins}m"
    return f"{mins}m"


def load_history():
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            return d
    except (OSError, ValueError):
        pass
    return {}


def save_history(data):
    tmp = f"{HISTORY_FILE}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, separators=(",", ":"))
        os.replace(tmp, HISTORY_FILE)
    except OSError:
        try:
            os.makedirs(RT_DIR, exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, separators=(",", ":"))
            os.replace(tmp, HISTORY_FILE)
        except OSError:
            pass


class SysCollector:
    def __init__(self, seed_history=True):
        self.cpu_temp_path, self.nvme_temp_path = _find_hwmon_temps()
        self.igpu_paths = _find_igpu_paths()
        self.freq_paths = sorted(
            glob.glob("/sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_cur_freq")
        )
        self.ncpu = os.cpu_count() or 1
        self.page_size = os.sysconf("SC_PAGE_SIZE")
        self.clk_tck = os.sysconf("SC_CLK_TCK")

        self.prev_cpu_total = None
        self.prev_cpu_cores = None
        self.prev_net = None
        self.prev_net_ts = None
        self.prev_rc6 = None
        self.prev_rc6_ts = None
        self.prev_procs = {}
        self.prev_proc_ts = None

        self.hist_cpu = []
        self.hist_mem = []
        self.hist_gpu = []
        self.hist_rx = []
        self.hist_tx = []

        if seed_history:
            old = load_history()
            for key, attr in (
                ("cpu", "hist_cpu"),
                ("mem", "hist_mem"),
                ("gpu", "hist_gpu"),
                ("rx", "hist_rx"),
                ("tx", "hist_tx"),
            ):
                vals = old.get(key)
                if isinstance(vals, list):
                    setattr(self, attr, [float(x) for x in vals[-HISTORY_LEN:]])

    def _read_cpu_raw(self, total_only=False):
        total = None
        cores = []
        txt = _read_text("/proc/stat") or ""
        for line in txt.splitlines():
            if not line.startswith("cpu"):
                break
            parts = line.split()
            name = parts[0]
            nums = [int(x) for x in parts[1:9]]
            while len(nums) < 8:
                nums.append(0)
            idle = nums[3] + nums[4]
            tot = sum(nums)
            if name == "cpu":
                total = (tot, idle)
                if total_only:
                    break
            else:
                cores.append((tot, idle))
        return total, cores

    def _read_cpu_freq_ghz(self):
        vals = []
        for p in self.freq_paths:
            khz = _read_int(p)
            if khz:
                vals.append(khz)
        if not vals:
            return None
        return (sum(vals) / len(vals)) / 1_000_000.0

    def _read_mem(self):
        needed = ("MemTotal", "MemAvailable", "MemFree", "SwapTotal", "SwapFree")
        info = {}
        txt = _read_text("/proc/meminfo") or ""
        for line in txt.splitlines():
            colon = line.find(":")
            if colon == -1:
                continue
            key = line[:colon]
            if key in needed:
                parts = line[colon + 1 :].split()
                if parts:
                    try:
                        info[key] = int(parts[0])  # KiB
                    except ValueError:
                        pass
                if len(info) == len(needed):
                    break
        total_kb = info.get("MemTotal", 0)
        avail_kb = info.get("MemAvailable", info.get("MemFree", 0))
        used_kb = max(0, total_kb - avail_kb)
        pct = (used_kb / total_kb * 100.0) if total_kb > 0 else 0.0
        swap_total = info.get("SwapTotal", 0)
        swap_free = info.get("SwapFree", 0)
        swap_used = max(0, swap_total - swap_free)
        swap_pct = (swap_used / swap_total * 100.0) if swap_total > 0 else 0.0
        return {
            "total_gb": total_kb / (1024.0 * 1024.0),
            "used_gb": used_kb / (1024.0 * 1024.0),
            "pct": pct,
            "swap_total_gb": swap_total / (1024.0 * 1024.0),
            "swap_used_gb": swap_used / (1024.0 * 1024.0),
            "swap_pct": swap_pct,
        }

    def _read_disk(self):
        try:
            st = os.statvfs("/")
            total = st.f_blocks * st.f_frsize
            avail = st.f_bavail * st.f_frsize
            used = max(0, total - st.f_bfree * st.f_frsize)
            pct = (used / (used + avail) * 100.0) if (used + avail) > 0 else 0.0
            return {
                "total_gb": total / (1024.0 ** 3),
                "used_gb": used / (1024.0 ** 3),
                "free_gb": avail / (1024.0 ** 3),
                "pct": pct,
            }
        except OSError:
            return {"total_gb": 0.0, "used_gb": 0.0, "free_gb": 0.0, "pct": 0.0}

    def _read_net(self, now):
        rx_total = 0
        tx_total = 0
        active_iface = ""
        best_bytes = -1
        txt = _read_text("/proc/net/dev") or ""
        for line in txt.splitlines()[2:]:
            if ":" not in line:
                continue
            iface, rest = line.split(":", 1)
            iface = iface.strip()
            if iface == "lo":
                continue
            cols = rest.split()
            if len(cols) < 10:
                continue
            rx = int(cols[0])
            tx = int(cols[8])
            rx_total += rx
            tx_total += tx
            state = _read_text(f"/sys/class/net/{iface}/operstate") or ""
            score = (rx + tx) if state == "up" else -1
            if score > best_bytes:
                best_bytes = score
                active_iface = iface
        if not active_iface:
            active_iface = "offline"

        rx_kbps = 0.0
        tx_kbps = 0.0
        if self.prev_net is not None and self.prev_net_ts is not None:
            dt = max(0.05, now - self.prev_net_ts)
            drx = max(0, rx_total - self.prev_net[0])
            dtx = max(0, tx_total - self.prev_net[1])
            rx_kbps = (drx / dt) / 1024.0
            tx_kbps = (dtx / dt) / 1024.0
        self.prev_net = (rx_total, tx_total)
        self.prev_net_ts = now
        return {"iface": active_iface, "rx_kbps": rx_kbps, "tx_kbps": tx_kbps}

    def _read_gpu(self, now):
        if not self.igpu_paths:
            return {"pct": 0.0, "freq_mhz": None, "max_mhz": None}
        freq = _read_int(self.igpu_paths["act"])
        max_f = _read_int(self.igpu_paths["max"])
        rc6 = _read_int(self.igpu_paths["rc6"])
        pct = 0.0
        if rc6 is not None:
            if self.prev_rc6 is not None and self.prev_rc6_ts is not None:
                dt_ms = max(1.0, (now - self.prev_rc6_ts) * 1000.0)
                d_rc6 = max(0.0, float(rc6 - self.prev_rc6))
                sleep_ratio = min(1.0, d_rc6 / dt_ms)
                pct = (1.0 - sleep_ratio) * 100.0
            self.prev_rc6 = rc6
            self.prev_rc6_ts = now
        return {"pct": pct, "freq_mhz": freq, "max_mhz": max_f}

    def _read_temp(self, path):
        raw = _read_int(path) if path else None
        if raw is None or raw <= 0:
            return None
        return raw / 1000.0 if raw > 200 else float(raw)

    def _read_top_procs(self, now, limit=4):
        cur = {}
        entries = []
        dt = (now - self.prev_proc_ts) if self.prev_proc_ts is not None else None
        for name in os.listdir("/proc"):
            if not name.isdigit():
                continue
            pid = int(name)
            try:
                with open(f"/proc/{pid}/stat", "r", encoding="utf-8") as f:
                    s = f.read()
                lpar = s.find("(")
                rpar = s.rfind(")")
                if lpar == -1 or rpar == -1:
                    continue
                comm = s[lpar + 1 : rpar]
                fields = s[rpar + 2 :].split()
                utime = int(fields[11])
                stime = int(fields[12])
                rss_pages = int(fields[21])
            except (OSError, ValueError, IndexError):
                continue
            cpu_ticks = utime + stime
            cur[pid] = cpu_ticks
            cpu_pct = 0.0
            if dt and dt > 0.05 and pid in self.prev_procs:
                d_ticks = max(0, cpu_ticks - self.prev_procs[pid])
                cpu_pct = (d_ticks / self.clk_tck) / dt * 100.0
            mem_mb = (rss_pages * self.page_size) / (1024.0 * 1024.0)
            entries.append((cpu_pct, mem_mb, comm, pid))

        self.prev_procs = cur
        self.prev_proc_ts = now
        entries.sort(key=lambda t: (t[0], t[1]), reverse=True)
        return [
            {"pid": pid, "name": comm, "cpu": cpu_pct, "mem_mb": mem_mb}
            for cpu_pct, mem_mb, comm, pid in entries[:limit]
        ]

    def sample(self, include_procs=False, record_history=True, minimal=False):
        now = time.monotonic()
        total, cores = self._read_cpu_raw(total_only=minimal)
        cpu_pct = 0.0
        core_pcts = [0.0] * len(cores)
        if total and self.prev_cpu_total:
            dtot = total[0] - self.prev_cpu_total[0]
            didle = total[1] - self.prev_cpu_total[1]
            if dtot > 0:
                cpu_pct = max(0.0, min(100.0, (1.0 - didle / dtot) * 100.0))
        if not minimal and self.prev_cpu_cores and len(self.prev_cpu_cores) == len(cores):
            for i, (t, idl) in enumerate(cores):
                pt, pidl = self.prev_cpu_cores[i]
                dt = t - pt
                if dt > 0:
                    core_pcts[i] = max(0.0, min(100.0, (1.0 - (idl - pidl) / dt) * 100.0))
        self.prev_cpu_total = total
        self.prev_cpu_cores = cores

        mem = self._read_mem()
        disk = {"total_gb": 0.0, "used_gb": 0.0, "free_gb": 0.0, "pct": 0.0} if minimal else self._read_disk()
        net = self._read_net(now)
        gpu = self._read_gpu(now)
        cpu_temp = self._read_temp(self.cpu_temp_path)
        nvme_temp = None if minimal else self._read_temp(self.nvme_temp_path)
        freq_ghz = None if minimal else self._read_cpu_freq_ghz()

        if minimal:
            load_1 = "0"
            uptime_s = 0.0
        else:
            load_txt = _read_text("/proc/loadavg") or "0 0 0"
            load_1 = load_txt.split()[0]
            up_txt = (_read_text("/proc/uptime") or "0").split()[0]
            uptime_s = float(up_txt)

        if record_history:
            for attr, val in (
                ("hist_cpu", round(cpu_pct, 1)),
                ("hist_mem", round(mem["pct"], 1)),
                ("hist_gpu", round(gpu["pct"], 1)),
                ("hist_rx", round(net["rx_kbps"], 1)),
                ("hist_tx", round(net["tx_kbps"], 1)),
            ):
                lst = getattr(self, attr)
                lst.append(val)
                if len(lst) > HISTORY_LEN:
                    del lst[: len(lst) - HISTORY_LEN]

        procs = self._read_top_procs(now) if include_procs else []
        return {
            "ts": time.time(),
            "cpu_pct": cpu_pct,
            "core_pcts": core_pcts,
            "freq_ghz": freq_ghz,
            "cpu_temp": cpu_temp,
            "nvme_temp": nvme_temp,
            "load_1": load_1,
            "uptime_s": uptime_s,
            "mem": mem,
            "disk": disk,
            "net": net,
            "gpu": gpu,
            "procs": procs,
            "history": {
                "cpu": self.hist_cpu,
                "mem": self.hist_mem,
                "gpu": self.hist_gpu,
                "rx": self.hist_rx,
                "tx": self.hist_tx,
            },
        }

    def format_waybar(self, snap):
        cpu = snap["cpu_pct"]
        mem = snap["mem"]["pct"]
        temp = snap["cpu_temp"]
        spark = sparkline(snap["history"]["cpu"], length=SPARK_PILL_LEN, max_val=100.0)
        cpu_col = _usage_color(cpu)
        mem_col = _usage_color(mem)

        parts = [
            f"<span color='{COL_ICON}'>󰻠</span>"
            f"<span color='{cpu_col}'>{cpu:.0f}%</span> "
            f"<span color='{cpu_col}'>{spark}</span>",
            f"<span color='{COL_ICON}'>󰍛</span>"
            f"<span color='{mem_col}'>{mem:.0f}%</span>",
        ]

        cls = "normal"
        if cpu >= 85 or mem >= 90 or (temp is not None and temp >= 82):
            cls = "critical"
        elif cpu >= 60 or mem >= 75 or (temp is not None and temp >= 68):
            cls = "warning"

        return {
            "text": " ".join(parts),
            "class": cls,
        }


def run_waybar():
    signal.signal(signal.SIGTERM, _handle_sig)
    signal.signal(signal.SIGINT, _handle_sig)
    collector = SysCollector(seed_history=True)
    # Short warm-up sample so first pill output has real CPU/GPU/net deltas
    collector.sample(include_procs=False, record_history=False, minimal=True)
    time.sleep(0.18)

    last_out = None
    while running:
        snap = collector.sample(include_procs=False, record_history=True, minimal=True)
        save_history(snap["history"])
        out = json.dumps(collector.format_waybar(snap), ensure_ascii=False)
        if out != last_out:
            print(out, flush=True)
            last_out = out
        _stop_event.wait(3.0)


def main():
    if "--waybar" in sys.argv[1:]:
        run_waybar()
        return
    collector = SysCollector(seed_history=True)
    collector.sample(include_procs=True, record_history=False)
    time.sleep(0.25)
    snap = collector.sample(include_procs=True, record_history=True)
    save_history(snap["history"])
    print(json.dumps(snap, ensure_ascii=False))


if __name__ == "__main__":
    main()
