#!/usr/bin/env python3
"""Lightweight on-demand Waybar dropdown menu using GTK3 + GtkLayerShell.

Usage: dropdown.py <power|bluetooth|wifi|sound|brightness|weather|control>
Zero idle footprint: exits immediately on action, Escape, backdrop click, or toggle.
"""

import glob
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time

import cairo
import hashlib
import re
import urllib.parse
import urllib.request
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, GtkLayerShell  # noqa: E402

RUNTIME_DIR = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
STATE_FILE = os.path.join(RUNTIME_DIR, "waybar-dropdown.state")

CSS = b"""
window#backdrop {
  background-color: transparent;
}

#card {
  background-color: rgba(223, 224, 246, 0.94);
  border: 1.5px solid rgba(141, 185, 240, 0.72);
  border-radius: 20px;
  padding: 10px;
  color: #1D1C35;
  font-family: "Google Sans Flex", "Symbols Nerd Font", "Noto Color Emoji", sans-serif;
  font-size: 13px;
  box-shadow: 0 16px 40px rgba(29, 28, 53, 0.24);
}

#header {
  padding: 4px 6px 6px 8px;
}

#header-title {
  font-weight: 700;
  font-size: 13px;
  color: #23233A;
}

#header-icon {
  font-size: 14px;
  color: #2B5DA3;
  margin-right: 8px;
}

switch {
  background-color: rgba(53, 50, 92, 0.24);
  border: none;
  border-radius: 999px;
  min-width: 36px;
  min-height: 20px;
  color: transparent;
}

switch:checked {
  background-color: #8DB9F0;
}

switch slider {
  background-color: #FFFFFF;
  border-radius: 999px;
  min-width: 16px;
  min-height: 16px;
  margin: 2px;
  box-shadow: 0 1px 4px rgba(35, 35, 58, 0.18);
}

switch:checked slider {
  background-color: #FFFFFF;
}

separator.menu-sep {
  background-color: rgba(53, 50, 92, 0.10);
  min-height: 1px;
  margin: 6px 4px;
}

button.menu-item {
  background: transparent;
  border: none;
  box-shadow: none;
  border-radius: 12px;
  padding: 8px 10px;
  margin: 1px 0;
  color: #23233A;
  font-family: "Google Sans Flex", "Symbols Nerd Font", "Noto Color Emoji", sans-serif;
  font-size: 13px;
  font-weight: 400;
}

button.menu-item:hover,
button.menu-item:focus {
  background-color: rgba(255, 255, 255, 0.68);
  color: #23233A;
}

button.menu-item.danger {
  background-color: #F5B69E;
  color: #1D1C35;
  font-weight: 700;
}

button.menu-item.danger:hover,
button.menu-item.danger:focus {
  background-color: #EE9F82;
  color: #1D1C35;
}

button.menu-item.active {
  background-color: rgba(141, 185, 240, 0.28);
  color: #1F4478;
}

button.menu-item.active:hover {
  background-color: rgba(141, 185, 240, 0.40);
  color: #1A365F;
}

label.item-icon {
  margin-right: 10px;
  min-width: 18px;
}

label.item-meta {
  font-size: 11px;
  color: #565578;
  margin-left: 8px;
}

label.item-meta.connected {
  color: #3B6EB5;
  font-weight: 600;
}

label.status-text {
  font-size: 12px;
  color: #565578;
  padding: 6px 10px;
}

label.status-text.error {
  color: #A63C44;
}

entry.pw-entry {
  background-color: rgba(255, 255, 255, 0.78);
  color: #23233A;
  border: 1px solid rgba(53, 50, 92, 0.14);
  border-radius: 999px;
  padding: 6px 12px;
  min-height: 0;
  caret-color: #3B6EB5;
}

entry.pw-entry:focus {
  border-color: #8DB9F0;
}

button.pw-btn {
  background-color: #35325C;
  color: #F5F4FC;
  border: none;
  border-radius: 999px;
  padding: 6px 14px;
  font-weight: 700;
  box-shadow: none;
}

button.pw-btn:hover {
  background-color: #464275;
  color: #FFFFFF;
}

scrolledwindow.list-scroll {
  background: transparent;
  border: none;
}

scrolledwindow.list-scroll overshoot,
scrolledwindow.list-scroll undershoot {
  background: transparent;
}

scrollbar slider {
  background-color: rgba(53, 50, 92, 0.22);
  border-radius: 999px;
  min-width: 4px;
}

label.header-value {
  font-size: 12px;
  color: #565578;
  margin-right: 8px;
}

label.section-title {
  font-size: 11px;
  font-weight: 700;
  color: #727194;
  padding: 4px 8px 2px 8px;
}

button.icon-pill {
  background-color: rgba(255, 255, 255, 0.72);
  color: #23233A;
  border: 1px solid rgba(255, 255, 255, 0.80);
  box-shadow: none;
  border-radius: 999px;
  padding: 4px 9px;
  min-width: 28px;
  min-height: 0;
}

button.icon-pill:hover {
  background-color: #8DB9F0;
  color: #23233A;
}

button.icon-pill.muted {
  background-color: rgba(245, 182, 158, 0.65);
  color: #8A3322;
  border-color: rgba(245, 182, 158, 0.85);
}

scale.dd-scale {
  padding: 8px 6px;
}

scale.dd-scale trough {
  background-color: rgba(53, 50, 92, 0.14);
  border-radius: 999px;
  min-height: 6px;
  border: none;
}

scale.dd-scale highlight {
  background-color: #8DB9F0;
  border-radius: 999px;
  min-height: 6px;
}

scale.dd-scale slider {
  background-color: #FFFFFF;
  border: 2px solid #8DB9F0;
  border-radius: 999px;
  min-width: 14px;
  min-height: 14px;
  margin: -5px 0;
  box-shadow: 0 2px 6px rgba(35, 35, 58, 0.22);
}

button.preset-btn {
  background-color: rgba(255, 255, 255, 0.60);
  color: #23233A;
  border: 1px solid rgba(255, 255, 255, 0.72);
  box-shadow: none;
  border-radius: 999px;
  padding: 5px 0;
  font-size: 12px;
  font-weight: 600;
}

button.preset-btn:hover {
  background-color: rgba(255, 255, 255, 0.88);
  color: #23233A;
}

button.preset-btn.active {
  background-color: #35325C;
  border-color: #35325C;
  color: #F5F4FC;
}

/* Weather dropdown */
.weather-hero {
  background-color: rgba(245, 182, 158, 0.30);
  border: 1px solid #F5B69E;
  border-radius: 16px;
  padding: 12px 14px;
  margin: 2px 2px 4px 2px;
}

label.weather-hero-icon {
  font-size: 38px;
  color: #D47652;
  margin-right: 12px;
  min-width: 44px;
}

label.weather-hero-temp {
  font-size: 26px;
  font-weight: 700;
  color: #23233A;
}

label.weather-hero-desc {
  font-size: 13px;
  color: #23233A;
}

label.weather-hero-sub {
  font-size: 11px;
  color: #565578;
}

.weather-stat {
  background-color: rgba(248, 248, 255, 0.78);
  border: 1px solid rgba(141, 185, 240, 0.45);
  border-radius: 12px;
  padding: 6px 8px;
}

label.weather-stat-label {
  font-size: 10px;
  color: #4A496B;
}

label.weather-stat-value {
  font-size: 12px;
  font-weight: 700;
  color: #1D1C35;
}

.weather-hour {
  background-color: rgba(248, 248, 255, 0.78);
  border: 1px solid rgba(141, 185, 240, 0.42);
  border-radius: 12px;
  padding: 6px 2px;
}

label.weather-hour-label {
  font-size: 10px;
  color: #4A496B;
}

label.weather-hour-icon {
  font-size: 15px;
  color: #2B5DA3;
  margin: 2px 0;
}

label.weather-hour-temp {
  font-size: 11px;
  font-weight: 700;
  color: #23233A;
}

label.weather-hour-pop {
  font-size: 9px;
  color: #3B6EB5;
}

.weather-day-row {
  padding: 4px 8px;
  border-radius: 10px;
}

label.weather-day-name {
  font-size: 12px;
  color: #23233A;
  min-width: 46px;
}

label.weather-day-icon {
  font-size: 14px;
  color: #3B6EB5;
  min-width: 24px;
}

label.weather-day-pop {
  font-size: 11px;
  color: #3B6EB5;
  min-width: 34px;
}

label.weather-day-range {
  font-size: 12px;
  font-weight: 600;
  color: #23233A;
}

button.weather-loc-btn {
  background-color: rgba(255, 255, 255, 0.62);
  color: #4A496B;
  border: 1px solid rgba(141, 185, 240, 0.45);
  box-shadow: none;
  border-radius: 999px;
  padding: 3px 9px;
  margin-right: 6px;
  min-height: 0;
  font-size: 11px;
  font-weight: 600;
}

button.weather-loc-btn:hover {
  background-color: rgba(141, 185, 240, 0.34);
  border-color: #8DB9F0;
  color: #1D1C35;
}

.weather-loc-panel {
  background-color: rgba(248, 248, 255, 0.86);
  border: 1px solid rgba(141, 185, 240, 0.60);
  border-radius: 14px;
  padding: 8px;
  margin: 2px 2px 6px 2px;
}

button.weather-loc-action {
  background-color: rgba(255, 255, 255, 0.72);
  color: #23233A;
  border: 1px solid rgba(141, 185, 240, 0.45);
  box-shadow: none;
  border-radius: 999px;
  padding: 4px 10px;
  font-size: 11px;
  font-weight: 600;
}

button.weather-loc-action:hover {
  background-color: rgba(141, 185, 240, 0.36);
  color: #1D1C35;
}

label.weather-footer {
  font-size: 10px;
  color: #727194;
  padding: 2px 6px 0 6px;
}

/* System Monitor dropdown */
.sys-card {
  background-color: rgba(248, 248, 255, 0.80);
  border: 1px solid rgba(141, 185, 240, 0.50);
  border-radius: 14px;
  padding: 9px 11px;
  margin: 2px 2px;
}

.sys-card.peach {
  background-color: rgba(245, 182, 158, 0.18);
  border-color: rgba(245, 182, 158, 0.72);
}

label.sys-title {
  font-size: 11px;
  font-weight: 700;
  color: #4A496B;
}

label.sys-value {
  font-size: 17px;
  font-weight: 700;
  color: #1D1C35;
}

label.sys-value-sm {
  font-size: 13px;
  font-weight: 700;
  color: #1D1C35;
}

label.sys-sub {
  font-size: 10px;
  color: #5E5D82;
}

label.sys-badge {
  background-color: rgba(53, 50, 92, 0.10);
  color: #35325C;
  border-radius: 999px;
  padding: 2px 8px;
  font-size: 10px;
  font-weight: 600;
  margin-right: 6px;
}

label.sys-rx {
  font-size: 11px;
  font-weight: 700;
  color: #2B5DA3;
}

label.sys-tx {
  font-size: 11px;
  font-weight: 700;
  color: #B85F3C;
}

.sys-proc-row {
  background-color: rgba(248, 248, 255, 0.64);
  border: 1px solid rgba(141, 185, 240, 0.30);
  border-radius: 10px;
  padding: 4px 8px;
}

label.sys-proc-name {
  font-size: 11px;
  font-weight: 600;
  color: #1D1C35;
}

label.sys-proc-meta {
  font-size: 10px;
  color: #4A496B;
}

progressbar.sys-bar trough {
  background-color: rgba(53, 50, 92, 0.12);
  border-radius: 999px;
  min-height: 6px;
  border: none;
}

progressbar.sys-bar progress {
  background-color: #8DB9F0;
  border-radius: 999px;
  min-height: 6px;
  border: none;
}

progressbar.sys-bar.peach progress {
  background-color: #F5B69E;
}

progressbar.sys-bar.indigo progress {
  background-color: #35325C;
}

progressbar.sys-bar.danger progress {
  background-color: #C95B63;
}

/* Control Center */
label.bat-badge {
  background-color: rgba(255, 255, 255, 0.68);
  border: 1px solid rgba(255, 255, 255, 0.80);
  color: #23233A;
  border-radius: 999px;
  padding: 3px 10px;
  font-size: 11px;
  font-weight: 600;
}

label.bat-badge.charging {
  background-color: #8DB9F0;
  border-color: #8DB9F0;
  color: #1D1C35;
}

label.bat-badge.warning {
  background-color: #F5B69E;
  border-color: #F5B69E;
  color: #1D1C35;
}

label.bat-badge.critical {
  background-color: #C95B63;
  color: #FFFFFF;
}

.cc-tile {
  background-color: rgba(248, 248, 255, 0.76);
  border: 1px solid rgba(141, 185, 240, 0.45);
  border-radius: 14px;
  padding: 4px;
}

.cc-tile.active {
  background-color: rgba(141, 185, 240, 0.36);
  border-color: #8DB9F0;
}

button.cc-tile-toggle {
  background-color: rgba(255, 255, 255, 0.82);
  color: #23233A;
  border: none;
  box-shadow: 0 1px 4px rgba(35, 35, 58, 0.10);
  border-radius: 999px;
  min-width: 34px;
  min-height: 34px;
  padding: 0;
  font-size: 15px;
}

button.cc-tile-toggle:hover {
  background-color: #FFFFFF;
}

button.cc-tile-toggle.active {
  background-color: #35325C;
  color: #F5F4FC;
}

button.cc-tile-toggle.active:hover {
  background-color: #464275;
}

button.cc-tile-body {
  background: transparent;
  border: none;
  box-shadow: none;
  border-radius: 10px;
  padding: 2px 6px;
  color: #23233A;
}

button.cc-tile-body:hover {
  background-color: rgba(255, 255, 255, 0.45);
}

label.cc-tile-title {
  font-size: 12px;
  font-weight: 700;
  color: #23233A;
}

label.cc-tile-sub {
  font-size: 10px;
  color: #565578;
}

label.cc-tile-chevron {
  font-size: 14px;
  color: #727194;
  margin-left: 2px;
}

.cc-slider-box {
  padding: 2px 4px;
}

label.cc-slider-icon {
  color: #3B6EB5;
  font-size: 14px;
  min-width: 20px;
  margin-right: 4px;
}

label.cc-slider-title {
  font-size: 12px;
  font-weight: 600;
  color: #23233A;
}

button.cc-back-btn {
  background: rgba(255, 255, 255, 0.56);
  border: 1px solid rgba(255, 255, 255, 0.72);
  box-shadow: none;
  border-radius: 999px;
  padding: 4px 10px;
  color: #23233A;
  font-size: 12px;
  font-weight: 600;
}

button.cc-back-btn:hover {
  background-color: #FFFFFF;
  color: #3B6EB5;
}

.music-top {
  padding: 4px 4px 2px 4px;
}

label.music-title {
  font-size: 13px;
  font-weight: 700;
  color: #1D1C35;
}

label.music-artist {
  font-size: 12px;
  color: #3A395B;
}

label.music-album {
  font-size: 11px;
  color: #5E5D82;
}

label.music-time {
  font-size: 10px;
  color: #4A496B;
}

button.music-ctrl {
  background-color: rgba(248, 248, 255, 0.82);
  border: 1px solid rgba(141, 185, 240, 0.45);
  box-shadow: none;
  border-radius: 999px;
  padding: 5px 14px;
  color: #1D1C35;
  font-size: 13px;
}

button.music-ctrl:hover {
  background-color: #8DB9F0;
  border-color: #8DB9F0;
  color: #1D1C35;
}

button.music-ctrl.primary {
  background-color: #35325C;
  border-color: #35325C;
  color: #F5F4FC;
  padding: 5px 18px;
}

button.music-ctrl.primary:hover {
  background-color: #2B5DA3;
  border-color: #2B5DA3;
  color: #FFFFFF;
}

button.music-action {
  background-color: rgba(255, 255, 255, 0.56);
  border: 1px solid rgba(141, 185, 240, 0.45);
  box-shadow: none;
  border-radius: 999px;
  padding: 4px 10px;
  color: #23233A;
  font-size: 11px;
  font-weight: 600;
}

button.music-action:hover {
  background-color: #FFFFFF;
  color: #2B5DA3;
}
"""


def run_cmd(args, timeout=15):
    try:
        res = subprocess.run(
            args, capture_output=True, text=True, timeout=timeout, check=False
        )
        return res.returncode, res.stdout, res.stderr
    except Exception as exc:
        return 1, "", str(exc)


def spawn_detached(cmd):
    subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def handle_single_instance(mode):
    """Toggle off if same mode is already open; otherwise replace the open dropdown."""
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            parts = f.read().strip().split(maxsplit=1)
        if len(parts) == 2:
            old_pid, old_mode = int(parts[0]), parts[1]
            cmdline_path = f"/proc/{old_pid}/cmdline"
            if old_pid != os.getpid() and os.path.exists(cmdline_path):
                with open(cmdline_path, "rb") as cf:
                    cmdline = cf.read().decode("utf-8", errors="ignore")
                if "dropdown.py" in cmdline:
                    try:
                        os.kill(old_pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                    if old_mode == mode:
                        try:
                            os.unlink(STATE_FILE)
                        except OSError:
                            pass
                        sys.exit(0)
    except (OSError, ValueError):
        pass

    with open(STATE_FILE, "w", encoding="utf-8") as f:
        f.write(f"{os.getpid()} {mode}\n")


def cleanup_state(*_args):
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            parts = f.read().strip().split(maxsplit=1)
        if parts and int(parts[0]) == os.getpid():
            os.unlink(STATE_FILE)
    except (OSError, ValueError):
        pass


def get_right_margin(card_width):
    """Align card below the clicked bar button, clamped cleanly inside the monitor."""
    default_margin = 9
    try:
        _, cursor_out, _ = run_cmd(["hyprctl", "cursorpos"], timeout=2)
        cx = int(cursor_out.strip().split(",")[0].strip())
        _, mon_out, _ = run_cmd(["hyprctl", "monitors", "-j"], timeout=2)
        monitors = json.loads(mon_out)
        mon = next((m for m in monitors if m.get("focused")), monitors[0])
        scale = float(mon.get("scale") or 1.0)
        mon_x = float(mon.get("x") or 0.0)
        mon_w = float(mon.get("width") or 1920) / scale
        rel_x = cx - mon_x
        margin_right = int(round(mon_w - (rel_x + card_width / 2.0)))
        max_margin = max(8, int(mon_w) - card_width - 8)
        return max(8, min(max_margin, margin_right))
    except Exception:
        return default_margin


def split_nmcli_escaped(line):
    """Split a terse `nmcli -t` line honoring backslash-escaped colons."""
    fields = []
    buf = []
    i = 0
    while i < len(line):
        ch = line[i]
        if ch == "\\" and i + 1 < len(line):
            buf.append(line[i + 1])
            i += 2
        elif ch == ":":
            fields.append("".join(buf))
            buf = []
            i += 1
        else:
            buf.append(ch)
            i += 1
    fields.append("".join(buf))
    return fields


def wifi_icon(signal_pct):
    if signal_pct >= 75:
        return "󰤨"
    if signal_pct >= 50:
        return "󰤥"
    if signal_pct >= 25:
        return "󰤢"
    return "󰤟"


def make_sep():
    sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
    sep.get_style_context().add_class("menu-sep")
    return sep


def make_item_button(icon, label_text, meta="", meta_connected=False, extra_classes=()):
    btn = Gtk.Button()
    btn.set_relief(Gtk.ReliefStyle.NONE)
    btn.set_can_focus(True)
    ctx = btn.get_style_context()
    ctx.add_class("menu-item")
    for cls in extra_classes:
        ctx.add_class(cls)

    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
    if icon:
        ic = Gtk.Label(label=icon)
        ic.set_xalign(0.5)
        ic.get_style_context().add_class("item-icon")
        row.pack_start(ic, False, False, 0)

    lbl = Gtk.Label(label=label_text)
    lbl.set_xalign(0.0)
    lbl.set_ellipsize(3)  # PANGO_ELLIPSIZE_END
    row.pack_start(lbl, True, True, 0)

    if meta:
        meta_lbl = Gtk.Label(label=meta)
        meta_lbl.set_xalign(1.0)
        mctx = meta_lbl.get_style_context()
        mctx.add_class("item-meta")
        if meta_connected:
            mctx.add_class("connected")
        row.pack_end(meta_lbl, False, False, 0)

    btn.add(row)
    return btn


def make_header(icon, title, on_toggle=None):
    hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
    hdr.set_name("header")

    ic = Gtk.Label(label=icon)
    ic.set_name("header-icon")
    hdr.pack_start(ic, False, False, 0)

    lbl = Gtk.Label(label=title)
    lbl.set_name("header-title")
    lbl.set_xalign(0.0)
    hdr.pack_start(lbl, True, True, 0)

    sw = None
    if on_toggle is not None:
        sw = Gtk.Switch()
        sw.set_valign(Gtk.Align.CENTER)
        sw.set_sensitive(False)
        sw.connect("state-set", on_toggle)
        hdr.pack_end(sw, False, False, 0)

    return hdr, sw


def clear_box(box):
    for child in box.get_children():
        box.remove(child)


def make_status_label(text, error=False):
    lbl = Gtk.Label(label=text)
    lbl.set_xalign(0.0)
    lbl.set_line_wrap(True)
    ctx = lbl.get_style_context()
    ctx.add_class("status-text")
    if error:
        ctx.add_class("error")
    return lbl


def build_power_menu(card, close_cb):
    actions = [
        ("󰒲", "Sleep", ["systemctl", "suspend"], ()),
        None,
        ("󰜉", "Reboot", ["systemctl", "reboot"], ()),
        ("⏻", "Shutdown", ["systemctl", "poweroff"], ("danger",)),
        (
            "󰍃",
            "Log out",
            ["loginctl", "terminate-user", os.environ.get("USER", "")],
            (),
        ),
    ]
    for entry in actions:
        if entry is None:
            card.pack_start(make_sep(), False, False, 0)
            continue
        icon, label, cmd, classes = entry
        btn = make_item_button(icon, label, extra_classes=classes)

        def on_click(_b, c=cmd):
            close_cb()
            spawn_detached(c)

        btn.connect("clicked", on_click)
        card.pack_start(btn, False, False, 0)


def build_bluetooth_menu(card, close_cb):
    updating_switch = [False]
    list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    status_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

    def set_status(text="", error=False):
        clear_box(status_box)
        if text:
            status_box.pack_start(make_status_label(text, error=error), False, False, 0)
            status_box.show_all()

    def on_switch_toggle(_sw, state):
        if updating_switch[0]:
            return False
        sw.set_sensitive(False)
        set_status("Turning Bluetooth on..." if state else "Turning Bluetooth off...")

        def worker():
            if state:
                run_cmd(["rfkill", "unblock", "bluetooth"], timeout=5)
                rc, _, err = run_cmd(["bluetoothctl", "power", "on"], timeout=8)
            else:
                rc, _, err = run_cmd(["bluetoothctl", "power", "off"], timeout=8)
            GLib.idle_add(after_toggle, rc, err.strip())

        threading.Thread(target=worker, daemon=True).start()
        return False

    def after_toggle(rc, err):
        if rc != 0:
            set_status(err or "Failed to toggle Bluetooth", error=True)
        else:
            set_status("")
        refresh()
        return False

    hdr, sw = make_header("󰂯", "Bluetooth", on_toggle=on_switch_toggle)
    card.pack_start(hdr, False, False, 0)
    card.pack_start(make_sep(), False, False, 0)

    list_box.pack_start(make_status_label("Loading..."), False, False, 0)
    card.pack_start(list_box, False, False, 0)
    card.pack_start(status_box, False, False, 0)
    card.pack_start(make_sep(), False, False, 0)

    manage_btn = make_item_button("󰒓", "Manage Devices")

    def on_manage(_b):
        close_cb()
        spawn_detached(["kitty", "--title=bluetui", "-e", "bluetui"])

    manage_btn.connect("clicked", on_manage)
    card.pack_start(manage_btn, False, False, 0)

    def fetch_state():
        _, show_out, _ = run_cmd(["bluetoothctl", "show"], timeout=5)
        powered = "Powered: yes" in show_out
        devices = []
        if powered:
            _, paired_out, _ = run_cmd(
                ["bluetoothctl", "devices", "Paired"], timeout=5
            )
            _, conn_out, _ = run_cmd(
                ["bluetoothctl", "devices", "Connected"], timeout=5
            )
            connected_macs = set()
            for line in conn_out.splitlines():
                parts = line.split(maxsplit=2)
                if len(parts) >= 2 and parts[0] == "Device":
                    connected_macs.add(parts[1])
            for line in paired_out.splitlines():
                parts = line.split(maxsplit=2)
                if len(parts) >= 3 and parts[0] == "Device":
                    mac, name = parts[1], parts[2]
                    devices.append((mac, name, mac in connected_macs))
            devices.sort(key=lambda d: (not d[2], d[1].lower()))
        GLib.idle_add(render, powered, devices)

    def refresh():
        threading.Thread(target=fetch_state, daemon=True).start()

    def connect_device(mac, name, is_connected):
        verb = "disconnect" if is_connected else "connect"
        set_status(f"{'Disconnecting' if is_connected else 'Connecting'} {name}...")

        def worker():
            rc, out, err = run_cmd(["bluetoothctl", verb, mac], timeout=18)
            msg = "" if rc == 0 else (err.strip() or out.strip().splitlines()[-1:] or ["Failed"])
            if isinstance(msg, list):
                msg = msg[0]
            GLib.idle_add(after_device, rc, msg)

        threading.Thread(target=worker, daemon=True).start()

    def after_device(rc, err):
        if rc != 0:
            set_status(err, error=True)
        else:
            set_status("")
        refresh()
        return False

    def render(powered, devices):
        updating_switch[0] = True
        sw.set_active(powered)
        sw.set_state(powered)
        sw.set_sensitive(True)
        updating_switch[0] = False

        clear_box(list_box)
        if not powered:
            list_box.pack_start(make_status_label("Bluetooth is off"), False, False, 0)
        elif not devices:
            list_box.pack_start(make_status_label("No paired devices"), False, False, 0)
        else:
            for mac, name, connected in devices:
                btn = make_item_button(
                    "󰂱" if connected else "󰂯",
                    name,
                    meta="Connected" if connected else "",
                    meta_connected=connected,
                    extra_classes=("active",) if connected else (),
                )
                btn.connect(
                    "clicked",
                    lambda _b, m=mac, n=name, c=connected: connect_device(m, n, c),
                )
                list_box.pack_start(btn, False, False, 0)
        list_box.show_all()
        return False

    refresh()


def build_wifi_menu(card, close_cb):
    updating_switch = [False]
    scroll = Gtk.ScrolledWindow()
    scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroll.set_propagate_natural_height(True)
    scroll.set_max_content_height(280)
    scroll.get_style_context().add_class("list-scroll")

    list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    scroll.add(list_box)

    prompt_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    status_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

    def set_status(text="", error=False):
        clear_box(status_box)
        if text:
            status_box.pack_start(make_status_label(text, error=error), False, False, 0)
            status_box.show_all()

    def clear_prompt():
        clear_box(prompt_box)
        prompt_box.hide()

    def on_switch_toggle(_sw, state):
        if updating_switch[0]:
            return False
        sw.set_sensitive(False)
        clear_prompt()
        set_status("Turning Wi-Fi on..." if state else "Turning Wi-Fi off...")

        def worker():
            rc, _, err = run_cmd(
                ["nmcli", "radio", "wifi", "on" if state else "off"], timeout=8
            )
            GLib.idle_add(after_toggle, rc, err.strip())

        threading.Thread(target=worker, daemon=True).start()
        return False

    def after_toggle(rc, err):
        if rc != 0:
            set_status(err or "Failed to toggle Wi-Fi", error=True)
        else:
            set_status("")
        refresh(rescan=False)
        return False

    hdr, sw = make_header("󰤨", "Wi-Fi", on_toggle=on_switch_toggle)
    card.pack_start(hdr, False, False, 0)
    card.pack_start(make_sep(), False, False, 0)

    list_box.pack_start(make_status_label("Loading..."), False, False, 0)
    card.pack_start(scroll, False, False, 0)
    card.pack_start(prompt_box, False, False, 0)
    card.pack_start(status_box, False, False, 0)
    card.pack_start(make_sep(), False, False, 0)

    rescan_btn = make_item_button("󰑐", "Rescan")
    rescan_btn.connect("clicked", lambda _b: refresh(rescan=True))
    card.pack_start(rescan_btn, False, False, 0)

    settings_btn = make_item_button("󰒓", "Network Settings")

    def on_settings(_b):
        close_cb()
        spawn_detached(["kitty", "--title=nmtui", "-e", "nmtui"])

    settings_btn.connect("clicked", on_settings)
    card.pack_start(settings_btn, False, False, 0)

    def show_password_prompt(ssid):
        clear_prompt()
        lbl = make_status_label(f"Password for {ssid}:")
        prompt_box.pack_start(lbl, False, False, 0)

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        row.set_margin_start(6)
        row.set_margin_end(6)
        row.set_margin_bottom(4)

        entry = Gtk.Entry()
        entry.set_visibility(False)
        entry.set_placeholder_text("Enter password")
        entry.get_style_context().add_class("pw-entry")
        row.pack_start(entry, True, True, 0)

        connect_btn = Gtk.Button(label="Connect")
        connect_btn.get_style_context().add_class("pw-btn")
        row.pack_end(connect_btn, False, False, 0)

        def submit(*_args):
            pw = entry.get_text()
            if not pw:
                return
            clear_prompt()
            set_status(f"Connecting to {ssid}...")

            def worker():
                rc, out, err = run_cmd(
                    ["nmcli", "dev", "wifi", "connect", ssid, "password", pw],
                    timeout=25,
                )
                GLib.idle_add(after_action, rc, (err or out).strip())

            threading.Thread(target=worker, daemon=True).start()

        entry.connect("activate", submit)
        connect_btn.connect("clicked", submit)
        prompt_box.pack_start(row, False, False, 0)
        prompt_box.show_all()
        entry.grab_focus()

    def after_action(rc, msg):
        if rc != 0:
            last = msg.splitlines()[-1] if msg else "Connection failed"
            set_status(last, error=True)
        else:
            set_status("")
        refresh(rescan=False)
        return False

    def handle_network_click(ssid, active, secured, saved):
        clear_prompt()
        if active:
            set_status(f"Disconnecting {ssid}...")

            def worker():
                rc, out, err = run_cmd(["nmcli", "con", "down", ssid], timeout=15)
                GLib.idle_add(after_action, rc, (err or out).strip())

            threading.Thread(target=worker, daemon=True).start()
            return

        if secured and not saved:
            show_password_prompt(ssid)
            return

        set_status(f"Connecting to {ssid}...")

        def worker():
            if saved:
                rc, out, err = run_cmd(["nmcli", "con", "up", ssid], timeout=20)
            else:
                rc, out, err = run_cmd(
                    ["nmcli", "dev", "wifi", "connect", ssid], timeout=20
                )
            GLib.idle_add(after_action, rc, (err or out).strip())

        threading.Thread(target=worker, daemon=True).start()

    def fetch_state(rescan):
        _, radio_out, _ = run_cmd(["nmcli", "radio", "wifi"], timeout=5)
        enabled = radio_out.strip() == "enabled"
        networks = []
        if enabled:
            _, saved_out, _ = run_cmd(
                ["nmcli", "-t", "-f", "NAME,TYPE", "con", "show"], timeout=5
            )
            saved_ssids = set()
            for line in saved_out.splitlines():
                parts = split_nmcli_escaped(line)
                if len(parts) >= 2 and parts[1] == "802-11-wireless":
                    saved_ssids.add(parts[0])

            _, wifi_out, _ = run_cmd(
                [
                    "nmcli",
                    "-t",
                    "-f",
                    "ACTIVE,SSID,SIGNAL,SECURITY",
                    "dev",
                    "wifi",
                    "list",
                    "--rescan",
                    "yes" if rescan else "no",
                ],
                timeout=15 if rescan else 5,
            )
            by_ssid = {}
            for line in wifi_out.splitlines():
                parts = split_nmcli_escaped(line)
                if len(parts) < 4:
                    continue
                active = parts[0] == "yes"
                ssid = parts[1].strip()
                if not ssid:
                    continue
                try:
                    sig = int(parts[2])
                except ValueError:
                    sig = 0
                sec = parts[3].strip()
                secured = bool(sec) and sec != "--"
                saved = ssid in saved_ssids
                prev = by_ssid.get(ssid)
                if prev is None or (active and not prev[1]) or (
                    active == prev[1] and sig > prev[2]
                ):
                    by_ssid[ssid] = (ssid, active, sig, secured, saved)

            networks = sorted(
                by_ssid.values(),
                key=lambda n: (not n[1], not n[4], -n[2], n[0].lower()),
            )[:12]

        GLib.idle_add(render, enabled, networks)

    def refresh(rescan=False):
        if rescan:
            set_status("Scanning...")
        rescan_btn.set_sensitive(False)
        threading.Thread(target=fetch_state, args=(rescan,), daemon=True).start()

    def render(enabled, networks):
        updating_switch[0] = True
        sw.set_active(enabled)
        sw.set_state(enabled)
        sw.set_sensitive(True)
        updating_switch[0] = False

        rescan_btn.set_sensitive(enabled)
        if status_box.get_children():
            lbl = status_box.get_children()[0]
            if isinstance(lbl, Gtk.Label) and lbl.get_text() == "Scanning...":
                set_status("")

        clear_box(list_box)
        if not enabled:
            list_box.pack_start(make_status_label("Wi-Fi is off"), False, False, 0)
        elif not networks:
            list_box.pack_start(make_status_label("No networks found"), False, False, 0)
        else:
            for ssid, active, sig, secured, saved in networks:
                meta = "Connected" if active else ("󰌾" if secured else "")
                btn = make_item_button(
                    wifi_icon(sig),
                    ssid,
                    meta=meta,
                    meta_connected=active,
                    extra_classes=("active",) if active else (),
                )
                btn.connect(
                    "clicked",
                    lambda _b, s=ssid, a=active, sec=secured, sv=saved: handle_network_click(
                        s, a, sec, sv
                    ),
                )
                list_box.pack_start(btn, False, False, 0)
        list_box.show_all()
        return False

    refresh(rescan=False)


def vol_icon(pct, muted=False):
    if muted or pct == 0:
        return "󰝟"
    if pct < 34:
        return "󰕿"
    if pct < 67:
        return "󰖀"
    return "󰕾"


def brightness_icon(pct):
    if pct < 25:
        return "󰃞"
    if pct < 50:
        return "󰃟"
    if pct < 75:
        return "󰃝"
    return "󰃠"


def parse_pactl_volume(obj):
    vols = obj.get("volume") or {}
    pcts = []
    for ch in vols.values():
        vp = ch.get("value_percent", "")
        if isinstance(vp, str) and vp.endswith("%"):
            try:
                pcts.append(int(vp[:-1].strip()))
            except ValueError:
                pass
    return int(round(sum(pcts) / len(pcts))) if pcts else 0


def make_throttled_applier(apply_fn, interval_ms=35):
    """Coalesce rapid slider drags so only the latest target executes."""
    state = {"pending": None, "timer": None}

    def flush():
        state["timer"] = None
        val = state["pending"]
        state["pending"] = None
        if val is not None:
            threading.Thread(target=apply_fn, args=(val,), daemon=True).start()
        return False

    def submit(val):
        state["pending"] = val
        if state["timer"] is None:
            state["timer"] = GLib.timeout_add(interval_ms, flush)

    return submit


def make_scale(min_val, max_val, step=1):
    adj = Gtk.Adjustment(value=min_val, lower=min_val, upper=max_val, step_increment=step, page_increment=5, page_size=0)
    scale = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL, adjustment=adj)
    scale.set_draw_value(False)
    scale.set_hexpand(True)
    scale.get_style_context().add_class("dd-scale")
    return scale


def build_sound_menu(card, close_cb):
    updating = [False]

    hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
    hdr.set_name("header")

    ic = Gtk.Label(label="󰕾")
    ic.set_name("header-icon")
    hdr.pack_start(ic, False, False, 0)

    title = Gtk.Label(label="Sound")
    title.set_name("header-title")
    title.set_xalign(0.0)
    hdr.pack_start(title, True, True, 0)

    pct_lbl = Gtk.Label(label="--%")
    pct_lbl.get_style_context().add_class("header-value")
    hdr.pack_start(pct_lbl, False, False, 0)

    mute_btn = Gtk.Button(label="󰕾")
    mute_btn.set_relief(Gtk.ReliefStyle.NONE)
    mute_btn.get_style_context().add_class("icon-pill")
    hdr.pack_end(mute_btn, False, False, 0)
    card.pack_start(hdr, False, False, 0)

    vol_scale = make_scale(0, 100, step=1)
    card.pack_start(vol_scale, False, False, 0)

    mic_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    card.pack_start(mic_box, False, False, 0)

    card.pack_start(make_sep(), False, False, 0)
    out_title = Gtk.Label(label="OUTPUT")
    out_title.set_xalign(0.0)
    out_title.get_style_context().add_class("section-title")
    card.pack_start(out_title, False, False, 0)

    sinks_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    sinks_box.pack_start(make_status_label("Loading..."), False, False, 0)
    card.pack_start(sinks_box, False, False, 0)

    card.pack_start(make_sep(), False, False, 0)
    mixer_btn = make_item_button("󰒓", "Audio Mixer")

    def on_mixer(_b):
        close_cb()
        spawn_detached(["pavucontrol"])

    mixer_btn.connect("clicked", on_mixer)
    card.pack_start(mixer_btn, False, False, 0)

    state = {"muted": False, "mic_muted": False, "mic_name": None}

    apply_sink_vol = make_throttled_applier(
        lambda v: run_cmd(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{v}%"], timeout=3)
    )
    apply_src_vol = make_throttled_applier(
        lambda v: run_cmd(["pactl", "set-source-volume", "@DEFAULT_SOURCE@", f"{v}%"], timeout=3)
    )

    def update_mute_ui(vol, muted):
        ic.set_text(vol_icon(vol, muted))
        mute_btn.set_label(vol_icon(vol, muted))
        pct_lbl.set_text("Muted" if muted else f"{vol}%")
        ctx = mute_btn.get_style_context()
        if muted:
            ctx.add_class("muted")
        else:
            ctx.remove_class("muted")

    def on_vol_change(sc):
        if updating[0]:
            return
        v = int(round(sc.get_value()))
        update_mute_ui(v, state["muted"])
        apply_sink_vol(v)

    def on_mute_click(_b):
        new_muted = not state["muted"]
        state["muted"] = new_muted
        update_mute_ui(int(round(vol_scale.get_value())), new_muted)
        threading.Thread(
            target=lambda: run_cmd(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"], timeout=3),
            daemon=True,
        ).start()

    vol_scale.connect("value-changed", on_vol_change)
    mute_btn.connect("clicked", on_mute_click)

    def select_sink(sink_name):
        def worker():
            run_cmd(["pactl", "set-default-sink", sink_name], timeout=4)
            GLib.idle_add(refresh)

        threading.Thread(target=worker, daemon=True).start()

    def fetch_state():
        _, def_sink, _ = run_cmd(["pactl", "get-default-sink"], timeout=3)
        default_sink = def_sink.strip()
        _, def_src, _ = run_cmd(["pactl", "get-default-source"], timeout=3)
        default_src = def_src.strip()

        sinks = []
        _, s_out, _ = run_cmd(["pactl", "-f", "json", "list", "sinks"], timeout=4)
        try:
            sinks = json.loads(s_out)
        except Exception:
            pass

        sources = []
        _, src_out, _ = run_cmd(["pactl", "-f", "json", "list", "sources"], timeout=4)
        try:
            sources = [
                s for s in json.loads(src_out) if not s.get("name", "").endswith(".monitor")
            ]
        except Exception:
            pass

        GLib.idle_add(render, default_sink, sinks, default_src, sources)

    def refresh():
        threading.Thread(target=fetch_state, daemon=True).start()
        return False

    def render(default_sink, sinks, default_src, sources):
        active_sink = next((s for s in sinks if s.get("name") == default_sink), sinks[0] if sinks else None)
        if active_sink is not None:
            vol = min(100, parse_pactl_volume(active_sink))
            muted = bool(active_sink.get("mute"))
            state["muted"] = muted
            updating[0] = True
            vol_scale.set_value(vol)
            updating[0] = False
            update_mute_ui(vol, muted)

        clear_box(mic_box)
        active_src = next((s for s in sources if s.get("name") == default_src), sources[0] if sources else None)
        if active_src is not None:
            mic_vol = min(100, parse_pactl_volume(active_src))
            mic_muted = bool(active_src.get("mute"))
            state["mic_muted"] = mic_muted
            state["mic_name"] = active_src.get("name")

            mic_box.pack_start(make_sep(), False, False, 0)
            mhdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
            mhdr.set_name("header")

            mic_lbl = Gtk.Label(label="Microphone")
            mic_lbl.set_xalign(0.0)
            mic_lbl.get_style_context().add_class("section-title")
            mic_lbl.set_margin_start(0)
            mhdr.pack_start(mic_lbl, True, True, 0)

            mic_pct = Gtk.Label(label="Muted" if mic_muted else f"{mic_vol}%")
            mic_pct.get_style_context().add_class("header-value")
            mhdr.pack_start(mic_pct, False, False, 0)

            mic_mute_btn = Gtk.Button(label="󰍭" if mic_muted else "󰍬")
            mic_mute_btn.set_relief(Gtk.ReliefStyle.NONE)
            mic_mute_btn.get_style_context().add_class("icon-pill")
            if mic_muted:
                mic_mute_btn.get_style_context().add_class("muted")
            mhdr.pack_end(mic_mute_btn, False, False, 0)
            mic_box.pack_start(mhdr, False, False, 0)

            mic_scale = make_scale(0, 100, step=1)
            mic_scale.set_value(mic_vol)

            def on_mic_vol(sc, pl=mic_pct):
                v = int(round(sc.get_value()))
                pl.set_text("Muted" if state["mic_muted"] else f"{v}%")
                apply_src_vol(v)

            def on_mic_mute(_b, mb=mic_mute_btn, pl=mic_pct, ms=mic_scale):
                nm = not state["mic_muted"]
                state["mic_muted"] = nm
                mb.set_label("󰍭" if nm else "󰍬")
                pl.set_text("Muted" if nm else f"{int(round(ms.get_value()))}%")
                ctx = mb.get_style_context()
                if nm:
                    ctx.add_class("muted")
                else:
                    ctx.remove_class("muted")
                threading.Thread(
                    target=lambda: run_cmd(["pactl", "set-source-mute", "@DEFAULT_SOURCE@", "toggle"], timeout=3),
                    daemon=True,
                ).start()

            mic_scale.connect("value-changed", on_mic_vol)
            mic_mute_btn.connect("clicked", on_mic_mute)
            mic_box.pack_start(mic_scale, False, False, 0)
            mic_box.show_all()

        clear_box(sinks_box)
        if not sinks:
            sinks_box.pack_start(make_status_label("No output devices"), False, False, 0)
        else:
            for s in sinks:
                name = s.get("name", "")
                desc = s.get("description") or name
                is_active = name == default_sink
                btn = make_item_button(
                    "󰕾" if is_active else "󰖀",
                    desc,
                    meta="●" if is_active else "",
                    meta_connected=is_active,
                    extra_classes=("active",) if is_active else (),
                )
                btn.connect("clicked", lambda _b, sn=name: select_sink(sn))
                sinks_box.pack_start(btn, False, False, 0)
        sinks_box.show_all()
        return False

    refresh()


def build_brightness_menu(card, _close_cb):
    updating = [False]

    hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
    hdr.set_name("header")

    ic = Gtk.Label(label="󰃠")
    ic.set_name("header-icon")
    hdr.pack_start(ic, False, False, 0)

    title = Gtk.Label(label="Brightness")
    title.set_name("header-title")
    title.set_xalign(0.0)
    hdr.pack_start(title, True, True, 0)

    pct_lbl = Gtk.Label(label="--%")
    pct_lbl.get_style_context().add_class("header-value")
    hdr.pack_end(pct_lbl, False, False, 0)
    card.pack_start(hdr, False, False, 0)

    scale = make_scale(5, 100, step=1)
    card.pack_start(scale, False, False, 0)

    presets_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    presets_row.set_margin_top(4)
    presets_row.set_margin_bottom(2)
    presets_row.set_margin_start(4)
    presets_row.set_margin_end(4)
    preset_btns = {}

    apply_brightness = make_throttled_applier(
        lambda v: run_cmd(["brightnessctl", "set", f"{v}%"], timeout=3)
    )

    def update_ui(v):
        ic.set_text(brightness_icon(v))
        pct_lbl.set_text(f"{v}%")
        for p, pb in preset_btns.items():
            ctx = pb.get_style_context()
            if abs(v - p) <= 2:
                ctx.add_class("active")
            else:
                ctx.remove_class("active")

    def on_scale_change(sc):
        if updating[0]:
            return
        v = int(round(sc.get_value()))
        update_ui(v)
        apply_brightness(v)

    for p in (25, 50, 75, 100):
        pb = Gtk.Button(label=f"{p}%")
        pb.set_relief(Gtk.ReliefStyle.NONE)
        pb.get_style_context().add_class("preset-btn")
        preset_btns[p] = pb

        def on_preset(_b, val=p):
            updating[0] = True
            scale.set_value(val)
            updating[0] = False
            update_ui(val)
            threading.Thread(
                target=lambda: run_cmd(["brightnessctl", "set", f"{val}%"], timeout=3),
                daemon=True,
            ).start()

        pb.connect("clicked", on_preset)
        presets_row.pack_start(pb, True, True, 0)

    card.pack_start(presets_row, False, False, 0)
    scale.connect("value-changed", on_scale_change)

    def fetch_state():
        rc, out, _ = run_cmd(["brightnessctl", "-m"], timeout=3)
        pct = None
        if rc == 0 and out.strip():
            parts = out.strip().split(",")
            if len(parts) >= 4 and parts[3].endswith("%"):
                try:
                    pct = int(parts[3][:-1])
                except ValueError:
                    pass
        GLib.idle_add(render, pct)

    def render(pct):
        if pct is None:
            pct_lbl.set_text("N/A")
            scale.set_sensitive(False)
            return False
        pct = max(5, min(100, pct))
        updating[0] = True
        scale.set_value(pct)
        updating[0] = False
        update_ui(pct)
        return False

    threading.Thread(target=fetch_state, daemon=True).start()


def read_battery_state():
    """Read battery capacity and status directly from sysfs (zero forks)."""
    bats = sorted(glob.glob("/sys/class/power_supply/BAT*"))
    if not bats:
        return None
    bat = bats[0]

    def read_text(name):
        try:
            with open(os.path.join(bat, name), "r", encoding="utf-8") as f:
                return f.read().strip()
        except OSError:
            return ""

    cap_s = read_text("capacity")
    try:
        cap = int(cap_s)
    except ValueError:
        return None
    status = read_text("status") or "Unknown"
    charging = status in ("Charging", "Full")
    icons_def = ["󰂎", "󰁺", "󰁻", "󰁼", "󰁽", "󰁾", "󰁿", "󰂀", "󰂁", "󰂂", "󰁹"]
    icons_chg = ["󰢟", "󰢜", "󰂆", "󰂇", "󰂈", "󰢝", "󰂉", "󰢞", "󰂊", "󰂋", "󰂅"]
    idx = max(0, min(10, cap // 10))
    icon = icons_chg[idx] if charging else icons_def[idx]
    cls = ""
    if status == "Charging":
        cls = "charging"
    elif status == "Discharging":
        if cap <= 10:
            cls = "critical"
        elif cap <= 20:
            cls = "warning"
    return {"capacity": cap, "status": status, "icon": icon, "class": cls}


def load_weather_module():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)
    import weather as weather_mod  # noqa: E402

    return weather_mod


def build_weather_menu(card, _close_cb):
    weather_mod = load_weather_module()

    hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
    hdr.set_name("header")

    ic = Gtk.Label(label="󰖕")
    ic.set_name("header-icon")
    hdr.pack_start(ic, False, False, 0)

    title = Gtk.Label(label="Weather")
    title.set_name("header-title")
    title.set_xalign(0.0)
    hdr.pack_start(title, True, True, 0)

    loc_lbl = Gtk.Label(label="󰍎  Location")
    loc_lbl.set_ellipsize(3)  # PANGO_ELLIPSIZE_END
    loc_lbl.set_max_width_chars(18)
    loc_btn = Gtk.Button()
    loc_btn.set_relief(Gtk.ReliefStyle.NONE)
    loc_btn.get_style_context().add_class("weather-loc-btn")
    loc_btn.set_tooltip_text("Edit location")
    loc_btn.add(loc_lbl)
    hdr.pack_start(loc_btn, False, False, 0)

    refresh_btn = Gtk.Button(label="󰑐")
    refresh_btn.set_relief(Gtk.ReliefStyle.NONE)
    refresh_btn.get_style_context().add_class("icon-pill")
    refresh_btn.set_tooltip_text("Refresh weather")
    hdr.pack_end(refresh_btn, False, False, 0)
    card.pack_start(hdr, False, False, 0)

    # Inline location editor (hidden until loc_btn is clicked)
    loc_panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    loc_panel.get_style_context().add_class("weather-loc-panel")
    loc_panel.set_no_show_all(True)

    search_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    loc_entry = Gtk.Entry()
    loc_entry.set_placeholder_text("Search city...")
    loc_entry.get_style_context().add_class("pw-entry")
    search_row.pack_start(loc_entry, True, True, 0)

    search_btn = Gtk.Button(label="Search")
    search_btn.set_relief(Gtk.ReliefStyle.NONE)
    search_btn.get_style_context().add_class("pw-btn")
    search_row.pack_end(search_btn, False, False, 0)
    loc_panel.pack_start(search_row, False, False, 0)

    loc_results = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    loc_panel.pack_start(loc_results, False, False, 0)

    loc_actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    auto_btn = Gtk.Button(label="󰆤  Auto (IP)")
    auto_btn.set_relief(Gtk.ReliefStyle.NONE)
    auto_btn.get_style_context().add_class("weather-loc-action")
    loc_actions.pack_start(auto_btn, False, False, 0)

    cancel_btn = Gtk.Button(label="Cancel")
    cancel_btn.set_relief(Gtk.ReliefStyle.NONE)
    cancel_btn.get_style_context().add_class("weather-loc-action")
    loc_actions.pack_end(cancel_btn, False, False, 0)
    loc_panel.pack_start(loc_actions, False, False, 0)

    card.pack_start(loc_panel, False, False, 0)

    body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    body.pack_start(make_status_label("Loading weather..."), False, False, 0)
    card.pack_start(body, False, False, 0)

    def format_loc_text(loc):
        city = (loc or {}).get("city") or ""
        region = (loc or {}).get("region") or ""
        if not city:
            return "Set location"
        return city if not region or region == city else f"{city}, {region}"

    def hide_loc_panel():
        loc_panel.hide()
        clear_box(loc_results)

    def show_loc_panel():
        clear_box(loc_results)
        saved = weather_mod.load_saved_location()
        if saved:
            loc_entry.set_text(saved.get("city") or "")
            loc_entry.select_region(0, -1)
        else:
            loc_entry.set_text("")
        for child in loc_panel.get_children():
            child.show_all()
        loc_panel.show()
        loc_entry.grab_focus()

    def apply_location(loc_data):
        hide_loc_panel()
        if loc_data is None:
            weather_mod.clear_saved_location()
            loc_lbl.set_text("󰍎  Detecting...")
        else:
            weather_mod.save_location(loc_data)
            loc_lbl.set_text(f"󰍎  {format_loc_text(loc_data)}")
        clear_box(body)
        body.pack_start(make_status_label("Updating weather..."), False, False, 0)
        body.show_all()
        do_fetch(force=True, signal_waybar=True)

    def do_search(*_args):
        query = loc_entry.get_text().strip()
        if not query:
            return
        clear_box(loc_results)
        loc_results.pack_start(make_status_label("Searching..."), False, False, 0)
        loc_results.show_all()
        search_btn.set_sensitive(False)

        def worker():
            try:
                matches = weather_mod.search_locations(query, count=6)
                err = None
            except Exception:
                matches = []
                err = "Lookup failed. Check connection."
            GLib.idle_add(show_results, matches, err)

        threading.Thread(target=worker, daemon=True).start()

    def show_results(matches, err):
        clear_box(loc_results)
        search_btn.set_sensitive(True)
        if err:
            loc_results.pack_start(make_status_label(err, error=True), False, False, 0)
        elif not matches:
            loc_results.pack_start(make_status_label("No matching locations found."), False, False, 0)
        else:
            for item in matches:
                meta_parts = [p for p in (item.get("region"), item.get("country")) if p]
                btn = make_item_button("󰍎", item["city"], meta=", ".join(meta_parts))
                btn.connect("clicked", lambda _b, loc_d=item: apply_location(loc_d))
                loc_results.pack_start(btn, False, False, 0)
        loc_results.show_all()
        return False

    loc_btn.connect(
        "clicked",
        lambda _b: hide_loc_panel() if loc_panel.get_visible() else show_loc_panel(),
    )
    search_btn.connect("clicked", do_search)
    loc_entry.connect("activate", do_search)
    auto_btn.connect("clicked", lambda _b: apply_location(None))
    cancel_btn.connect("clicked", lambda _b: hide_loc_panel())

    def render(data):
        clear_box(body)
        if not data or not data.get("current"):
            body.pack_start(
                make_status_label("Unable to fetch weather. Check connection.", error=True),
                False,
                False,
                0,
            )
            body.show_all()
            refresh_btn.set_sensitive(True)
            return False

        cur = data["current"]
        loc = data.get("location") or {}
        loc_lbl.set_text(f"󰍎  {format_loc_text(loc)}")
        loc_btn.set_tooltip_text(
            "Edit location (custom)" if loc.get("manual") else "Edit location (auto-detected)"
        )
        ic.set_text(cur.get("icon", "󰖕"))

        # Hero row
        hero = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        hero.get_style_context().add_class("weather-hero")
        h_ic = Gtk.Label(label=cur.get("icon", "󰖕"))
        h_ic.get_style_context().add_class("weather-hero-icon")
        hero.pack_start(h_ic, False, False, 0)

        h_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        h_temp = Gtk.Label(label=f"{cur.get('temp', '--')}°C")
        h_temp.set_xalign(0.0)
        h_temp.get_style_context().add_class("weather-hero-temp")
        h_col.pack_start(h_temp, False, False, 0)

        h_desc = Gtk.Label(label=cur.get("desc", ""))
        h_desc.set_xalign(0.0)
        h_desc.get_style_context().add_class("weather-hero-desc")
        h_col.pack_start(h_desc, False, False, 0)

        feels = cur.get("feels_like")
        high = cur.get("high")
        low = cur.get("low")
        sub_parts = []
        if feels is not None:
            sub_parts.append(f"Feels {feels}°")
        if high is not None and low is not None:
            sub_parts.append(f"H {high}°  L {low}°")
        h_sub = Gtk.Label(label="  ·  ".join(sub_parts))
        h_sub.set_xalign(0.0)
        h_sub.get_style_context().add_class("weather-hero-sub")
        h_col.pack_start(h_sub, False, False, 0)

        hero.pack_start(h_col, True, True, 0)
        body.pack_start(hero, False, False, 0)

        # Stats 2x3 grid
        grid = Gtk.Grid()
        grid.set_column_spacing(6)
        grid.set_row_spacing(6)
        grid.set_column_homogeneous(True)
        grid.set_margin_start(2)
        grid.set_margin_end(2)

        wind_val = "--"
        if cur.get("wind_speed") is not None:
            wd = cur.get("wind_dir", "")
            wind_val = f"{cur['wind_speed']} km/h {wd}".strip()

        stats = [
            ("󰖎  Humidity", f"{cur.get('humidity', '--')}%"),
            ("󰖝  Wind", wind_val),
            ("󰖙  UV Index", f"{cur.get('uv_index', '--')}"),
            ("󰈈  Visibility", f"{cur['visibility_km']} km" if cur.get("visibility_km") is not None else "--"),
            ("󰡵  Pressure", f"{cur.get('pressure', '--')} hPa"),
            ("󰖖  Rain chance", f"{cur.get('rain_chance', 0)}%"),
        ]
        for idx, (s_lbl, s_val) in enumerate(stats):
            tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            tile.get_style_context().add_class("weather-stat")
            l1 = Gtk.Label(label=s_lbl)
            l1.set_xalign(0.0)
            l1.get_style_context().add_class("weather-stat-label")
            l2 = Gtk.Label(label=s_val)
            l2.set_xalign(0.0)
            l2.get_style_context().add_class("weather-stat-value")
            tile.pack_start(l1, False, False, 0)
            tile.pack_start(l2, False, False, 0)
            grid.attach(tile, idx % 3, idx // 3, 1, 1)
        body.pack_start(grid, False, False, 0)

        # Hourly strip
        hours = data.get("hourly") or []
        if hours:
            body.pack_start(make_sep(), False, False, 0)
            sec = Gtk.Label(label="NEXT HOURS")
            sec.set_xalign(0.0)
            sec.get_style_context().add_class("section-title")
            body.pack_start(sec, False, False, 0)

            h_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
            h_row.set_homogeneous(True)
            h_row.set_margin_start(2)
            h_row.set_margin_end(2)
            for h in hours[:6]:
                vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
                vbox.get_style_context().add_class("weather-hour")
                hl = Gtk.Label(label=h.get("label", ""))
                hl.get_style_context().add_class("weather-hour-label")
                hi = Gtk.Label(label=h.get("icon", "󰖐"))
                hi.get_style_context().add_class("weather-hour-icon")
                ht = Gtk.Label(label=f"{h['temp']}°" if h.get("temp") is not None else "--")
                ht.get_style_context().add_class("weather-hour-temp")
                vbox.pack_start(hl, False, False, 0)
                vbox.pack_start(hi, False, False, 0)
                vbox.pack_start(ht, False, False, 0)
                pop = int(h.get("pop") or 0)
                if pop >= 10:
                    hp = Gtk.Label(label=f"{pop}%")
                    hp.get_style_context().add_class("weather-hour-pop")
                    vbox.pack_start(hp, False, False, 0)
                h_row.pack_start(vbox, True, True, 0)
            body.pack_start(h_row, False, False, 0)

        # Daily forecast
        days = data.get("daily") or []
        if days:
            body.pack_start(make_sep(), False, False, 0)
            fsec = Gtk.Label(label="FORECAST")
            fsec.set_xalign(0.0)
            fsec.get_style_context().add_class("section-title")
            body.pack_start(fsec, False, False, 0)

            for d in days[:4]:
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
                row.get_style_context().add_class("weather-day-row")
                dl = Gtk.Label(label=d.get("label", ""))
                dl.set_xalign(0.0)
                dl.get_style_context().add_class("weather-day-name")
                di = Gtk.Label(label=d.get("icon", "󰖐"))
                di.get_style_context().add_class("weather-day-icon")
                dd = Gtk.Label(label=d.get("desc", ""))
                dd.set_xalign(0.0)
                dd.set_ellipsize(3)
                dd.get_style_context().add_class("weather-hero-sub")
                pop = int(d.get("pop") or 0)
                dp = Gtk.Label(label=f"󰖖 {pop}%" if pop >= 10 else "")
                dp.set_xalign(1.0)
                dp.get_style_context().add_class("weather-day-pop")
                dr = Gtk.Label(
                    label=f"{d.get('low', '--')}° / {d.get('high', '--')}°"
                )
                dr.set_xalign(1.0)
                dr.get_style_context().add_class("weather-day-range")

                row.pack_start(dl, False, False, 0)
                row.pack_start(di, False, False, 0)
                row.pack_start(dd, True, True, 0)
                row.pack_start(dp, False, False, 0)
                row.pack_end(dr, False, False, 0)
                body.pack_start(row, False, False, 0)

        # Footer: sunrise / sunset / updated
        foot_parts = []
        if cur.get("sunrise"):
            foot_parts.append(f"󰖜 {cur['sunrise']}")
        if cur.get("sunset"):
            foot_parts.append(f"󰖛 {cur['sunset']}")
        if data.get("updated_label"):
            foot_parts.append(f"Updated {data['updated_label']}")
        if foot_parts:
            body.pack_start(make_sep(), False, False, 0)
            foot = Gtk.Label(label="   ·   ".join(foot_parts))
            foot.set_xalign(0.5)
            foot.get_style_context().add_class("weather-footer")
            body.pack_start(foot, False, False, 0)

        body.show_all()
        refresh_btn.set_sensitive(True)
        return False

    def do_fetch(force=False, signal_waybar=False):
        refresh_btn.set_sensitive(False)

        def worker():
            data = weather_mod.fetch_weather(force=force)
            if signal_waybar and data:
                run_cmd(["pkill", "-RTMIN+8", "waybar"], timeout=2)
            GLib.idle_add(render, data)

        threading.Thread(target=worker, daemon=True).start()

    refresh_btn.connect("clicked", lambda _b: do_fetch(force=True, signal_waybar=True))

    cached = weather_mod.load_cache()
    if cached and cached.get("current"):
        render(cached)
        if time.time() - float(cached.get("fetched_at", 0)) >= weather_mod.WEATHER_TTL:
            do_fetch(force=True, signal_waybar=True)
    else:
        do_fetch(force=True, signal_waybar=True)


def load_sysmon_module():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)
    import sysmon as sysmon_mod  # noqa: E402

    return sysmon_mod


def _cairo_area_graph(cr, width, height, values, max_val, line_rgb, fill_rgb, fill_alpha=0.28):
    """Draw a smooth anti-aliased area chart with subtle gridlines and end dot."""
    pad_t, pad_b, pad_x = 4.0, 3.0, 2.0
    gw = max(1.0, width - pad_x * 2)
    gh = max(1.0, height - pad_t - pad_b)

    # Subtle horizontal gridlines
    cr.set_source_rgba(0.21, 0.20, 0.36, 0.09)
    cr.set_line_width(1.0)
    for frac in (0.25, 0.5, 0.75):
        y = pad_t + gh * frac
        cr.move_to(pad_x, y)
        cr.line_to(width - pad_x, y)
        cr.stroke()

    if not values:
        return
    pts_vals = list(values)
    if len(pts_vals) == 1:
        pts_vals = [pts_vals[0], pts_vals[0]]
    hi = max(max_val, 1.0)
    n = len(pts_vals)
    coords = []
    for i, v in enumerate(pts_vals):
        x = pad_x + (i / (n - 1)) * gw
        ratio = max(0.0, min(1.0, float(v) / hi))
        y = pad_t + gh * (1.0 - ratio)
        coords.append((x, y))

    # Build smooth cubic spline path
    def trace_curve():
        cr.move_to(coords[0][0], coords[0][1])
        for i in range(1, len(coords)):
            x0, y0 = coords[i - 1]
            x1, y1 = coords[i]
            mx = (x0 + x1) * 0.5
            cr.curve_to(mx, y0, mx, y1, x1, y1)

    # Vertical gradient area fill
    grad = cairo.LinearGradient(0, pad_t, 0, height - pad_b)
    grad.add_color_stop_rgba(0.0, fill_rgb[0], fill_rgb[1], fill_rgb[2], fill_alpha)
    grad.add_color_stop_rgba(1.0, fill_rgb[0], fill_rgb[1], fill_rgb[2], 0.02)
    trace_curve()
    cr.line_to(coords[-1][0], height - pad_b)
    cr.line_to(coords[0][0], height - pad_b)
    cr.close_path()
    cr.set_source(grad)
    cr.fill()

    # Crisp stroke
    trace_curve()
    cr.set_source_rgba(line_rgb[0], line_rgb[1], line_rgb[2], 0.95)
    cr.set_line_width(2.0)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.stroke()

    # End point dot
    lx, ly = coords[-1]
    cr.set_source_rgba(1.0, 1.0, 1.0, 0.95)
    cr.arc(lx, ly, 3.6, 0, 6.2831853)
    cr.fill()
    cr.set_source_rgba(line_rgb[0], line_rgb[1], line_rgb[2], 1.0)
    cr.arc(lx, ly, 2.3, 0, 6.2831853)
    cr.fill()


def _cairo_rounded_rect(cr, x, y, w, h, r):
    r = min(r, w * 0.5, h * 0.5)
    if r <= 0:
        cr.rectangle(x, y, w, h)
        return
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -1.5707963, 0)
    cr.arc(x + w - r, y + h - r, r, 0, 1.5707963)
    cr.arc(x + r, y + h - r, r, 1.5707963, 3.1415926)
    cr.arc(x + r, y + r, r, 3.1415926, 4.7123890)
    cr.close_path()


def _cairo_core_bars(cr, width, height, core_pcts):
    if not core_pcts:
        return
    n = len(core_pcts)
    gap = 4.0
    bw = max(4.0, (width - gap * (n - 1)) / n)
    for i, pct in enumerate(core_pcts):
        x = i * (bw + gap)
        # Track
        _cairo_rounded_rect(cr, x, 0, bw, height, 3.0)
        cr.set_source_rgba(0.21, 0.20, 0.36, 0.10)
        cr.fill()
        # Filled bar
        ratio = max(0.06, min(1.0, float(pct) / 100.0))
        bh = max(3.0, height * ratio)
        y = height - bh
        _cairo_rounded_rect(cr, x, y, bw, bh, 3.0)
        if pct >= 85:
            cr.set_source_rgba(0.79, 0.36, 0.39, 0.92)  # #C95B63
        elif pct >= 60:
            cr.set_source_rgba(0.93, 0.62, 0.51, 0.95)  # deep peach
        else:
            cr.set_source_rgba(0.55, 0.73, 0.94, 0.95)  # #8DB9F0
        cr.fill()


def build_system_menu(card, close_cb):
    sysmon_mod = load_sysmon_module()
    collector = sysmon_mod.SysCollector(seed_history=True)
    state = {"snap": None}

    # Theme RGB palettes
    BLUE_LINE = (0.17, 0.36, 0.64)    # #2B5DA3
    BLUE_FILL = (0.55, 0.73, 0.94)    # #8DB9F0
    PEACH_LINE = (0.72, 0.37, 0.24)   # #B85F3C
    PEACH_FILL = (0.96, 0.71, 0.62)   # #F5B69E
    INDIGO_LINE = (0.21, 0.20, 0.36)  # #35325C
    INDIGO_FILL = (0.21, 0.20, 0.36)

    # Header
    hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
    hdr.set_name("header")

    ic = Gtk.Label(label="󰍛")
    ic.set_name("header-icon")
    hdr.pack_start(ic, False, False, 0)

    title = Gtk.Label(label="System")
    title.set_name("header-title")
    title.set_xalign(0.0)
    hdr.pack_start(title, True, True, 0)

    up_badge = Gtk.Label(label="up --")
    up_badge.get_style_context().add_class("sys-badge")
    hdr.pack_start(up_badge, False, False, 0)

    term_bin = shutil.which("btop") or shutil.which("htop")
    if term_bin:
        mon_btn = Gtk.Button(label="󰞷")
        mon_btn.set_relief(Gtk.ReliefStyle.NONE)
        mon_btn.get_style_context().add_class("icon-pill")
        mon_btn.set_tooltip_text(f"Open {os.path.basename(term_bin)}")

        def on_open_mon(_b):
            close_cb()
            spawn_detached(["ghostty", "-e", term_bin])

        mon_btn.connect("clicked", on_open_mon)
        hdr.pack_end(mon_btn, False, False, 0)

    card.pack_start(hdr, False, False, 0)

    # CPU card with live area graph + per-core bars
    cpu_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    cpu_card.get_style_context().add_class("sys-card")

    cpu_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    cpu_lbl_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
    cpu_t = Gtk.Label(label="󰻠  CPU")
    cpu_t.set_xalign(0.0)
    cpu_t.get_style_context().add_class("sys-title")
    cpu_sub = Gtk.Label(label="-- GHz  ·  load --")
    cpu_sub.set_xalign(0.0)
    cpu_sub.get_style_context().add_class("sys-sub")
    cpu_lbl_col.pack_start(cpu_t, False, False, 0)
    cpu_lbl_col.pack_start(cpu_sub, False, False, 0)
    cpu_top.pack_start(cpu_lbl_col, True, True, 0)

    cpu_val_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
    cpu_val = Gtk.Label(label="--%")
    cpu_val.set_xalign(1.0)
    cpu_val.get_style_context().add_class("sys-value")
    cpu_temp_lbl = Gtk.Label(label="--°C")
    cpu_temp_lbl.set_xalign(1.0)
    cpu_temp_lbl.get_style_context().add_class("sys-sub")
    cpu_val_col.pack_start(cpu_val, False, False, 0)
    cpu_val_col.pack_start(cpu_temp_lbl, False, False, 0)
    cpu_top.pack_end(cpu_val_col, False, False, 0)
    cpu_card.pack_start(cpu_top, False, False, 0)

    cpu_graph = Gtk.DrawingArea()
    cpu_graph.set_size_request(-1, 56)

    def on_draw_cpu(_w, cr):
        alloc = cpu_graph.get_allocation()
        vals = collector.hist_cpu
        _cairo_area_graph(cr, alloc.width, alloc.height, vals, 100.0, BLUE_LINE, BLUE_FILL, 0.34)
        return False

    cpu_graph.connect("draw", on_draw_cpu)
    cpu_card.pack_start(cpu_graph, False, False, 0)

    core_area = Gtk.DrawingArea()
    core_area.set_size_request(-1, 14)

    def on_draw_cores(_w, cr):
        snap = state["snap"]
        if snap:
            alloc = core_area.get_allocation()
            _cairo_core_bars(cr, alloc.width, alloc.height, snap.get("core_pcts") or [])
        return False

    core_area.connect("draw", on_draw_cores)
    cpu_card.pack_start(core_area, False, False, 0)
    card.pack_start(cpu_card, False, False, 0)

    # Memory card with live peach area graph + swap bar
    mem_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    mem_card.get_style_context().add_class("sys-card")
    mem_card.get_style_context().add_class("peach")

    mem_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    mem_lbl_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
    mem_t = Gtk.Label(label="󰍛  MEMORY")
    mem_t.set_xalign(0.0)
    mem_t.get_style_context().add_class("sys-title")
    mem_sub = Gtk.Label(label="-- / -- GiB")
    mem_sub.set_xalign(0.0)
    mem_sub.get_style_context().add_class("sys-sub")
    mem_lbl_col.pack_start(mem_t, False, False, 0)
    mem_lbl_col.pack_start(mem_sub, False, False, 0)
    mem_top.pack_start(mem_lbl_col, True, True, 0)

    mem_val = Gtk.Label(label="--%")
    mem_val.set_xalign(1.0)
    mem_val.get_style_context().add_class("sys-value")
    mem_top.pack_end(mem_val, False, False, 0)
    mem_card.pack_start(mem_top, False, False, 0)

    mem_graph = Gtk.DrawingArea()
    mem_graph.set_size_request(-1, 50)

    def on_draw_mem(_w, cr):
        alloc = mem_graph.get_allocation()
        _cairo_area_graph(cr, alloc.width, alloc.height, collector.hist_mem, 100.0, PEACH_LINE, PEACH_FILL, 0.36)
        return False

    mem_graph.connect("draw", on_draw_mem)
    mem_card.pack_start(mem_graph, False, False, 0)

    swap_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    swap_lbl = Gtk.Label(label="Swap --")
    swap_lbl.set_xalign(0.0)
    swap_lbl.get_style_context().add_class("sys-sub")
    swap_bar = Gtk.ProgressBar()
    swap_bar.set_valign(Gtk.Align.CENTER)
    swap_bar.get_style_context().add_class("sys-bar")
    swap_bar.get_style_context().add_class("peach")
    swap_row.pack_start(swap_lbl, False, False, 0)
    swap_row.pack_start(swap_bar, True, True, 0)
    mem_card.pack_start(swap_row, False, False, 0)
    card.pack_start(mem_card, False, False, 0)

    # Bottom dual cards: Network + GPU/Storage
    mid_grid = Gtk.Grid()
    mid_grid.set_column_spacing(6)
    mid_grid.set_column_homogeneous(True)

    # Network card
    net_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
    net_card.get_style_context().add_class("sys-card")
    net_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
    net_t = Gtk.Label(label="󰤨  NET")
    net_t.set_xalign(0.0)
    net_t.get_style_context().add_class("sys-title")
    net_if = Gtk.Label(label="--")
    net_if.set_xalign(1.0)
    net_if.get_style_context().add_class("sys-sub")
    net_hdr.pack_start(net_t, True, True, 0)
    net_hdr.pack_end(net_if, False, False, 0)
    net_card.pack_start(net_hdr, False, False, 0)

    net_graph = Gtk.DrawingArea()
    net_graph.set_size_request(-1, 38)

    def on_draw_net(_w, cr):
        alloc = net_graph.get_allocation()
        rx_v = collector.hist_rx
        tx_v = collector.hist_tx
        hi = max(50.0, max(rx_v or [0.0]), max(tx_v or [0.0]))
        _cairo_area_graph(cr, alloc.width, alloc.height, rx_v, hi, BLUE_LINE, BLUE_FILL, 0.28)
        _cairo_area_graph(cr, alloc.width, alloc.height, tx_v, hi, PEACH_LINE, PEACH_FILL, 0.20)
        return False

    net_graph.connect("draw", on_draw_net)
    net_card.pack_start(net_graph, False, False, 0)

    net_rates = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
    rx_lbl = Gtk.Label(label="↓ 0 KB/s")
    rx_lbl.set_xalign(0.0)
    rx_lbl.get_style_context().add_class("sys-rx")
    tx_lbl = Gtk.Label(label="↑ 0 KB/s")
    tx_lbl.set_xalign(1.0)
    tx_lbl.get_style_context().add_class("sys-tx")
    net_rates.pack_start(rx_lbl, True, True, 0)
    net_rates.pack_end(tx_lbl, False, False, 0)
    net_card.pack_start(net_rates, False, False, 0)

    # GPU + Disk card
    gd_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    gd_card.get_style_context().add_class("sys-card")

    gpu_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
    gpu_t = Gtk.Label(label="󰢮  GPU")
    gpu_t.set_xalign(0.0)
    gpu_t.get_style_context().add_class("sys-title")
    gpu_val = Gtk.Label(label="--%")
    gpu_val.set_xalign(1.0)
    gpu_val.get_style_context().add_class("sys-value-sm")
    gpu_row.pack_start(gpu_t, True, True, 0)
    gpu_row.pack_end(gpu_val, False, False, 0)
    gd_card.pack_start(gpu_row, False, False, 0)

    gpu_graph = Gtk.DrawingArea()
    gpu_graph.set_size_request(-1, 24)

    def on_draw_gpu(_w, cr):
        alloc = gpu_graph.get_allocation()
        _cairo_area_graph(cr, alloc.width, alloc.height, collector.hist_gpu, 100.0, INDIGO_LINE, INDIGO_FILL, 0.20)
        return False

    gpu_graph.connect("draw", on_draw_gpu)
    gd_card.pack_start(gpu_graph, False, False, 0)

    disk_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
    disk_t = Gtk.Label(label="󰋊  DISK")
    disk_t.set_xalign(0.0)
    disk_t.get_style_context().add_class("sys-title")
    disk_val = Gtk.Label(label="--%")
    disk_val.set_xalign(1.0)
    disk_val.get_style_context().add_class("sys-sub")
    disk_row.pack_start(disk_t, True, True, 0)
    disk_row.pack_end(disk_val, False, False, 0)
    gd_card.pack_start(disk_row, False, False, 0)

    disk_bar = Gtk.ProgressBar()
    disk_bar.get_style_context().add_class("sys-bar")
    disk_bar.get_style_context().add_class("indigo")
    gd_card.pack_start(disk_bar, False, False, 0)

    mid_grid.attach(net_card, 0, 0, 1, 1)
    mid_grid.attach(gd_card, 1, 0, 1, 1)
    card.pack_start(mid_grid, False, False, 0)

    # Top processes section
    card.pack_start(make_sep(), False, False, 0)
    psec = Gtk.Label(label="TOP PROCESSES")
    psec.set_xalign(0.0)
    psec.get_style_context().add_class("section-title")
    card.pack_start(psec, False, False, 0)

    proc_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
    proc_box.set_margin_start(2)
    proc_box.set_margin_end(2)
    card.pack_start(proc_box, False, False, 0)

    def render_snap(snap):
        state["snap"] = snap
        up_badge.set_text(f"up {sysmon_mod.fmt_uptime(snap['uptime_s'])}")

        cpu_val.set_text(f"{snap['cpu_pct']:.0f}%")
        freq_s = f"{snap['freq_ghz']:.2f} GHz" if snap.get("freq_ghz") else "-- GHz"
        cpu_sub.set_text(f"{freq_s}  ·  load {snap['load_1']}")
        if snap.get("cpu_temp") is not None:
            nt = f"  ·  NVMe {snap['nvme_temp']:.0f}°" if snap.get("nvme_temp") is not None else ""
            cpu_temp_lbl.set_text(f"󰔏 {snap['cpu_temp']:.0f}°C{nt}")
        else:
            cpu_temp_lbl.set_text("")

        mem = snap["mem"]
        mem_val.set_text(f"{mem['pct']:.0f}%")
        mem_sub.set_text(f"{mem['used_gb']:.1f} / {mem['total_gb']:.1f} GiB")
        if mem["swap_total_gb"] > 0.05:
            swap_lbl.set_text(f"Swap {mem['swap_used_gb']:.1f}/{mem['swap_total_gb']:.1f}G")
            swap_bar.set_fraction(max(0.0, min(1.0, mem["swap_pct"] / 100.0)))
            swap_row.show()
        else:
            swap_row.hide()

        net = snap["net"]
        net_if.set_text(net["iface"])
        rx_lbl.set_text(f"↓ {sysmon_mod.fmt_rate(net['rx_kbps'])}")
        tx_lbl.set_text(f"↑ {sysmon_mod.fmt_rate(net['tx_kbps'])}")

        gpu = snap["gpu"]
        gf = f" · {gpu['freq_mhz']}MHz" if gpu.get("freq_mhz") is not None else ""
        gpu_val.set_text(f"{gpu['pct']:.0f}%{gf}")

        disk = snap["disk"]
        disk_val.set_text(f"{disk['used_gb']:.0f}/{disk['total_gb']:.0f}G ({disk['pct']:.0f}%)")
        disk_bar.set_fraction(max(0.0, min(1.0, disk["pct"] / 100.0)))
        dctx = disk_bar.get_style_context()
        if disk["pct"] >= 90:
            dctx.add_class("danger")
        else:
            dctx.remove_class("danger")

        clear_box(proc_box)
        for p in snap.get("procs") or []:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            row.get_style_context().add_class("sys-proc-row")
            nl = Gtk.Label(label=p["name"][:22])
            nl.set_xalign(0.0)
            nl.set_ellipsize(3)
            nl.get_style_context().add_class("sys-proc-name")
            ml = Gtk.Label(label=f"{p['cpu']:4.1f}%  ·  {p['mem_mb']:.0f} MB")
            ml.set_xalign(1.0)
            ml.get_style_context().add_class("sys-proc-meta")
            row.pack_start(nl, True, True, 0)
            row.pack_end(ml, False, False, 0)
            proc_box.pack_start(row, False, False, 0)
        proc_box.show_all()

        cpu_graph.queue_draw()
        core_area.queue_draw()
        mem_graph.queue_draw()
        net_graph.queue_draw()
        gpu_graph.queue_draw()

    # Initial warm-up sample so first live render has real CPU/GPU/net/proc deltas
    collector.sample(include_procs=True, record_history=False)

    def first_tick():
        snap = collector.sample(include_procs=True, record_history=True)
        render_snap(snap)
        return False

    def periodic_tick():
        snap = collector.sample(include_procs=True, record_history=True)
        render_snap(snap)
        return True

    timers = [
        GLib.timeout_add(200, first_tick),
        GLib.timeout_add(1000, periodic_tick),
    ]

    def on_destroy(*_args):
        for tid in timers:
            try:
                GLib.source_remove(tid)
            except Exception:
                pass
        timers.clear()

    card.connect("destroy", on_destroy)


def build_control_menu(card, close_cb):
    """Unified Control Center: Battery, Wi-Fi, Bluetooth, Brightness, Sound & Mic."""
    stack = Gtk.Stack()
    stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
    stack.set_transition_duration(140)
    stack.set_vhomogeneous(False)
    stack.set_hhomogeneous(True)
    card.pack_start(stack, False, False, 0)

    main_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    wifi_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    bt_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    audio_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)

    stack.add_named(main_page, "main")
    stack.add_named(wifi_page, "wifi")
    stack.add_named(bt_page, "bluetooth")
    stack.add_named(audio_page, "audio")

    def make_back_header(page_box):
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        back_btn = Gtk.Button(label="‹  Back")
        back_btn.set_relief(Gtk.ReliefStyle.NONE)
        back_btn.get_style_context().add_class("cc-back-btn")

        def on_back(_b):
            stack.set_visible_child_name("main")
            refresh_all()

        back_btn.connect("clicked", on_back)
        row.pack_start(back_btn, False, False, 0)
        page_box.pack_start(row, False, False, 0)

    # Sub-pages built lazily when first opened for instant popup open time
    built = {"wifi": False, "bluetooth": False, "audio": False}

    def open_wifi():
        clear_box(wifi_page)
        make_back_header(wifi_page)
        build_wifi_menu(wifi_page, close_cb)
        wifi_page.show_all()
        built["wifi"] = True
        stack.set_visible_child_name("wifi")

    def open_bt():
        clear_box(bt_page)
        make_back_header(bt_page)
        build_bluetooth_menu(bt_page, close_cb)
        bt_page.show_all()
        built["bluetooth"] = True
        stack.set_visible_child_name("bluetooth")

    def open_audio():
        clear_box(audio_page)
        make_back_header(audio_page)
        build_sound_menu(audio_page, close_cb)
        audio_page.show_all()
        built["audio"] = True
        stack.set_visible_child_name("audio")

    # ---- MAIN PAGE ----
    hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
    hdr.set_name("header")

    h_title = Gtk.Label(label="Control Center")
    h_title.set_name("header-title")
    h_title.set_xalign(0.0)
    hdr.pack_start(h_title, True, True, 0)

    bat_lbl = Gtk.Label(label="")
    bat_lbl.get_style_context().add_class("bat-badge")
    hdr.pack_end(bat_lbl, False, False, 0)
    main_page.pack_start(hdr, False, False, 0)

    def update_battery():
        bat = read_battery_state()
        if bat is None:
            bat_lbl.hide()
            return
        suffix = f" · {bat['status']}" if bat["status"] in ("Charging", "Full") else ""
        bat_lbl.set_text(f"{bat['icon']}  {bat['capacity']}%{suffix}")
        ctx = bat_lbl.get_style_context()
        for c in ("charging", "warning", "critical"):
            ctx.remove_class(c)
        if bat["class"]:
            ctx.add_class(bat["class"])
        bat_lbl.show()

    update_battery()

    # Quick Toggle Tiles (Wi-Fi & Bluetooth)
    tiles_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    tiles_row.set_homogeneous(True)
    tiles_row.set_margin_start(2)
    tiles_row.set_margin_end(2)

    def make_toggle_tile(icon, title_text, on_toggle_click, on_open_click):
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        box.get_style_context().add_class("cc-tile")

        tbtn = Gtk.Button(label=icon)
        tbtn.set_relief(Gtk.ReliefStyle.NONE)
        tbtn.get_style_context().add_class("cc-tile-toggle")
        tbtn.connect("clicked", on_toggle_click)
        box.pack_start(tbtn, False, False, 0)

        obtn = Gtk.Button()
        obtn.set_relief(Gtk.ReliefStyle.NONE)
        obtn.get_style_context().add_class("cc-tile-body")
        obtn.connect("clicked", on_open_click)

        orow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        ocol = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        tl = Gtk.Label(label=title_text)
        tl.set_xalign(0.0)
        tl.get_style_context().add_class("cc-tile-title")
        sl = Gtk.Label(label="...")
        sl.set_xalign(0.0)
        sl.set_ellipsize(3)
        sl.get_style_context().add_class("cc-tile-sub")
        ocol.pack_start(tl, False, False, 0)
        ocol.pack_start(sl, False, False, 0)
        orow.pack_start(ocol, True, True, 0)

        chev = Gtk.Label(label="›")
        chev.get_style_context().add_class("cc-tile-chevron")
        orow.pack_end(chev, False, False, 0)
        obtn.add(orow)
        box.pack_start(obtn, True, True, 0)
        return box, tbtn, sl

    state = {
        "wifi_on": False,
        "bt_on": False,
        "vol_muted": False,
        "mic_muted": False,
        "updating_vol": False,
        "updating_mic": False,
        "updating_bri": False,
    }

    def on_wifi_toggle(_b):
        target = not state["wifi_on"]
        wifi_tbtn.set_sensitive(False)
        wifi_sub.set_text("Turning on..." if target else "Turning off...")

        def worker():
            run_cmd(["nmcli", "radio", "wifi", "on" if target else "off"], timeout=8)
            GLib.idle_add(refresh_net_bt)

        threading.Thread(target=worker, daemon=True).start()

    def on_bt_toggle(_b):
        target = not state["bt_on"]
        bt_tbtn.set_sensitive(False)
        bt_sub.set_text("Turning on..." if target else "Turning off...")

        def worker():
            if target:
                run_cmd(["rfkill", "unblock", "bluetooth"], timeout=5)
                run_cmd(["bluetoothctl", "power", "on"], timeout=8)
            else:
                run_cmd(["bluetoothctl", "power", "off"], timeout=8)
            GLib.idle_add(refresh_net_bt)

        threading.Thread(target=worker, daemon=True).start()

    wifi_tile, wifi_tbtn, wifi_sub = make_toggle_tile(
        "󰤨", "Wi-Fi", on_wifi_toggle, lambda _b: open_wifi()
    )
    bt_tile, bt_tbtn, bt_sub = make_toggle_tile(
        "󰂯", "Bluetooth", on_bt_toggle, lambda _b: open_bt()
    )
    tiles_row.pack_start(wifi_tile, True, True, 0)
    tiles_row.pack_start(bt_tile, True, True, 0)
    main_page.pack_start(tiles_row, False, False, 0)
    main_page.pack_start(make_sep(), False, False, 0)

    # Brightness Slider + Presets
    bri_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
    bri_box.get_style_context().add_class("cc-slider-box")
    bri_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
    bri_ic = Gtk.Label(label="󰃠")
    bri_ic.get_style_context().add_class("cc-slider-icon")
    bri_title = Gtk.Label(label="Brightness")
    bri_title.set_xalign(0.0)
    bri_title.get_style_context().add_class("cc-slider-title")
    bri_pct = Gtk.Label(label="--%")
    bri_pct.get_style_context().add_class("header-value")
    bri_hdr.pack_start(bri_ic, False, False, 0)
    bri_hdr.pack_start(bri_title, True, True, 0)
    bri_hdr.pack_end(bri_pct, False, False, 0)
    bri_box.pack_start(bri_hdr, False, False, 0)

    bri_scale = make_scale(5, 100, step=1)
    bri_box.pack_start(bri_scale, False, False, 0)

    presets_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
    presets_row.set_margin_start(4)
    presets_row.set_margin_end(4)
    presets_row.set_margin_bottom(2)
    preset_btns = {}

    apply_bri = make_throttled_applier(
        lambda v: run_cmd(["brightnessctl", "set", f"{v}%"], timeout=3)
    )

    def update_bri_ui(v):
        bri_ic.set_text(brightness_icon(v))
        bri_pct.set_text(f"{v}%")
        for p, pb in preset_btns.items():
            ctx = pb.get_style_context()
            if abs(v - p) <= 2:
                ctx.add_class("active")
            else:
                ctx.remove_class("active")

    def on_bri_change(sc):
        if state["updating_bri"]:
            return
        v = int(round(sc.get_value()))
        update_bri_ui(v)
        apply_bri(v)

    for p in (25, 50, 75, 100):
        pb = Gtk.Button(label=f"{p}%")
        pb.set_relief(Gtk.ReliefStyle.NONE)
        pb.get_style_context().add_class("preset-btn")
        preset_btns[p] = pb

        def on_preset(_b, val=p):
            state["updating_bri"] = True
            bri_scale.set_value(val)
            state["updating_bri"] = False
            update_bri_ui(val)
            threading.Thread(
                target=lambda: run_cmd(["brightnessctl", "set", f"{val}%"], timeout=3),
                daemon=True,
            ).start()

        pb.connect("clicked", on_preset)
        presets_row.pack_start(pb, True, True, 0)

    bri_box.pack_start(presets_row, False, False, 0)
    bri_scale.connect("value-changed", on_bri_change)
    main_page.pack_start(bri_box, False, False, 0)

    # Sound Slider
    vol_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
    vol_box.get_style_context().add_class("cc-slider-box")
    vol_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
    vol_ic = Gtk.Label(label="󰕾")
    vol_ic.get_style_context().add_class("cc-slider-icon")
    vol_title = Gtk.Label(label="Sound")
    vol_title.set_xalign(0.0)
    vol_title.get_style_context().add_class("cc-slider-title")
    vol_pct = Gtk.Label(label="--%")
    vol_pct.get_style_context().add_class("header-value")
    vol_mute = Gtk.Button(label="󰕾")
    vol_mute.set_relief(Gtk.ReliefStyle.NONE)
    vol_mute.get_style_context().add_class("icon-pill")
    vol_hdr.pack_start(vol_ic, False, False, 0)
    vol_hdr.pack_start(vol_title, True, True, 0)
    vol_hdr.pack_start(vol_pct, False, False, 0)
    vol_hdr.pack_end(vol_mute, False, False, 0)
    vol_box.pack_start(vol_hdr, False, False, 0)

    vol_scale = make_scale(0, 100, step=1)
    vol_box.pack_start(vol_scale, False, False, 0)
    main_page.pack_start(vol_box, False, False, 0)

    apply_sink_vol = make_throttled_applier(
        lambda v: run_cmd(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{v}%"], timeout=3)
    )

    def update_vol_ui(v, muted):
        icon = vol_icon(v, muted)
        vol_ic.set_text(icon)
        vol_mute.set_label(icon)
        vol_pct.set_text("Muted" if muted else f"{v}%")
        ctx = vol_mute.get_style_context()
        if muted:
            ctx.add_class("muted")
        else:
            ctx.remove_class("muted")

    def on_vol_change(sc):
        if state["updating_vol"]:
            return
        v = int(round(sc.get_value()))
        update_vol_ui(v, state["vol_muted"])
        apply_sink_vol(v)

    def on_vol_mute(_b):
        nm = not state["vol_muted"]
        state["vol_muted"] = nm
        update_vol_ui(int(round(vol_scale.get_value())), nm)
        threading.Thread(
            target=lambda: run_cmd(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"], timeout=3),
            daemon=True,
        ).start()

    vol_scale.connect("value-changed", on_vol_change)
    vol_mute.connect("clicked", on_vol_mute)

    # Microphone Slider
    mic_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
    mic_box.get_style_context().add_class("cc-slider-box")
    mic_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
    mic_ic = Gtk.Label(label="󰍬")
    mic_ic.get_style_context().add_class("cc-slider-icon")
    mic_title = Gtk.Label(label="Microphone")
    mic_title.set_xalign(0.0)
    mic_title.get_style_context().add_class("cc-slider-title")
    mic_pct = Gtk.Label(label="--%")
    mic_pct.get_style_context().add_class("header-value")
    mic_mute = Gtk.Button(label="󰍬")
    mic_mute.set_relief(Gtk.ReliefStyle.NONE)
    mic_mute.get_style_context().add_class("icon-pill")
    mic_hdr.pack_start(mic_ic, False, False, 0)
    mic_hdr.pack_start(mic_title, True, True, 0)
    mic_hdr.pack_start(mic_pct, False, False, 0)
    mic_hdr.pack_end(mic_mute, False, False, 0)
    mic_box.pack_start(mic_hdr, False, False, 0)

    mic_scale = make_scale(0, 100, step=1)
    mic_box.pack_start(mic_scale, False, False, 0)
    main_page.pack_start(mic_box, False, False, 0)

    apply_src_vol = make_throttled_applier(
        lambda v: run_cmd(["pactl", "set-source-volume", "@DEFAULT_SOURCE@", f"{v}%"], timeout=3)
    )

    def update_mic_ui(v, muted):
        mic_ic.set_text("󰍭" if muted else "󰍬")
        mic_mute.set_label("󰍭" if muted else "󰍬")
        mic_pct.set_text("Muted" if muted else f"{v}%")
        ctx = mic_mute.get_style_context()
        if muted:
            ctx.add_class("muted")
        else:
            ctx.remove_class("muted")

    def on_mic_change(sc):
        if state["updating_mic"]:
            return
        v = int(round(sc.get_value()))
        update_mic_ui(v, state["mic_muted"])
        apply_src_vol(v)

    def on_mic_mute(_b):
        nm = not state["mic_muted"]
        state["mic_muted"] = nm
        update_mic_ui(int(round(mic_scale.get_value())), nm)
        threading.Thread(
            target=lambda: run_cmd(["pactl", "set-source-mute", "@DEFAULT_SOURCE@", "toggle"], timeout=3),
            daemon=True,
        ).start()

    mic_scale.connect("value-changed", on_mic_change)
    mic_mute.connect("clicked", on_mic_mute)

    main_page.pack_start(make_sep(), False, False, 0)

    out_btn = make_item_button("󰕾", "Audio Output & Mixer", meta="›")
    out_btn.connect("clicked", lambda _b: open_audio())
    main_page.pack_start(out_btn, False, False, 0)

    def render_net_bt(wifi_on, ssid, bt_on, bt_name):
        state["wifi_on"] = wifi_on
        state["bt_on"] = bt_on
        wifi_tbtn.set_sensitive(True)
        bt_tbtn.set_sensitive(True)

        w_ctx = wifi_tile.get_style_context()
        wt_ctx = wifi_tbtn.get_style_context()
        if wifi_on:
            w_ctx.add_class("active")
            wt_ctx.add_class("active")
            wifi_tbtn.set_label("󰤨")
            wifi_sub.set_text(ssid or "On")
        else:
            w_ctx.remove_class("active")
            wt_ctx.remove_class("active")
            wifi_tbtn.set_label("󰤭")
            wifi_sub.set_text("Off")

        b_ctx = bt_tile.get_style_context()
        bt_ctx = bt_tbtn.get_style_context()
        if bt_on:
            b_ctx.add_class("active")
            bt_ctx.add_class("active")
            bt_tbtn.set_label("󰂱" if bt_name else "󰂯")
            bt_sub.set_text(bt_name or "On")
        else:
            b_ctx.remove_class("active")
            bt_ctx.remove_class("active")
            bt_tbtn.set_label("󰂲")
            bt_sub.set_text("Off")
        return False

    def refresh_net_bt():
        def worker():
            _, radio_out, _ = run_cmd(["nmcli", "radio", "wifi"], timeout=4)
            wifi_on = radio_out.strip() == "enabled"
            ssid = ""
            if wifi_on:
                _, act_out, _ = run_cmd(
                    ["nmcli", "-t", "-f", "ACTIVE,SSID", "dev", "wifi"], timeout=4
                )
                for line in act_out.splitlines():
                    parts = split_nmcli_escaped(line)
                    if len(parts) >= 2 and parts[0] == "yes" and parts[1].strip():
                        ssid = parts[1].strip()
                        break

            _, show_out, _ = run_cmd(["bluetoothctl", "show"], timeout=4)
            bt_on = "Powered: yes" in show_out
            bt_name = ""
            if bt_on:
                _, conn_out, _ = run_cmd(
                    ["bluetoothctl", "devices", "Connected"], timeout=4
                )
                names = []
                for line in conn_out.splitlines():
                    parts = line.split(maxsplit=2)
                    if len(parts) >= 3 and parts[0] == "Device":
                        names.append(parts[2])
                if len(names) == 1:
                    bt_name = names[0]
                elif len(names) > 1:
                    bt_name = f"{len(names)} connected"

            GLib.idle_add(render_net_bt, wifi_on, ssid, bt_on, bt_name)

        threading.Thread(target=worker, daemon=True).start()
        return False

    def render_bri(pct):
        if pct is None:
            bri_pct.set_text("N/A")
            bri_scale.set_sensitive(False)
            return False
        pct = max(5, min(100, pct))
        state["updating_bri"] = True
        bri_scale.set_value(pct)
        state["updating_bri"] = False
        update_bri_ui(pct)
        return False

    def render_audio(vol, muted, mic_vol, mic_muted, has_mic):
        state["vol_muted"] = muted
        state["updating_vol"] = True
        vol_scale.set_value(vol)
        state["updating_vol"] = False
        update_vol_ui(vol, muted)

        if has_mic:
            state["mic_muted"] = mic_muted
            state["updating_mic"] = True
            mic_scale.set_value(mic_vol)
            state["updating_mic"] = False
            update_mic_ui(mic_vol, mic_muted)
            mic_box.show()
        else:
            mic_box.hide()
        return False

    def refresh_sliders():
        def bri_worker():
            rc, out, _ = run_cmd(["brightnessctl", "-m"], timeout=3)
            pct = None
            if rc == 0 and out.strip():
                parts = out.strip().split(",")
                if len(parts) >= 4 and parts[3].endswith("%"):
                    try:
                        pct = int(parts[3][:-1])
                    except ValueError:
                        pass
            GLib.idle_add(render_bri, pct)

        def audio_worker():
            _, def_sink, _ = run_cmd(["pactl", "get-default-sink"], timeout=3)
            _, def_src, _ = run_cmd(["pactl", "get-default-source"], timeout=3)
            ds, dr = def_sink.strip(), def_src.strip()

            sinks, sources = [], []
            _, s_out, _ = run_cmd(["pactl", "-f", "json", "list", "sinks"], timeout=4)
            try:
                sinks = json.loads(s_out)
            except Exception:
                pass
            _, src_out, _ = run_cmd(["pactl", "-f", "json", "list", "sources"], timeout=4)
            try:
                sources = [
                    s for s in json.loads(src_out) if not s.get("name", "").endswith(".monitor")
                ]
            except Exception:
                pass

            active_s = next((s for s in sinks if s.get("name") == ds), sinks[0] if sinks else None)
            vol = min(100, parse_pactl_volume(active_s)) if active_s else 0
            muted = bool(active_s.get("mute")) if active_s else False

            active_src = next((s for s in sources if s.get("name") == dr), sources[0] if sources else None)
            has_mic = active_src is not None
            mic_vol = min(100, parse_pactl_volume(active_src)) if has_mic else 0
            mic_muted = bool(active_src.get("mute")) if has_mic else False
            GLib.idle_add(render_audio, vol, muted, mic_vol, mic_muted, has_mic)

        threading.Thread(target=bri_worker, daemon=True).start()
        threading.Thread(target=audio_worker, daemon=True).start()

    def refresh_all():
        update_battery()
        refresh_net_bt()
        refresh_sliders()

    refresh_all()


def build_music_menu(card, quit_app):
    """Frosted-glass music popup replacing the desktop eww-music widget."""
    fallback_art = os.path.expanduser("~/.local/share/icons/music.png")
    player_re = re.compile(r"firefox|zen", re.I)
    music_script = os.path.expanduser("~/.config/waybar/musicbar.sh")
    lyrics_script = os.path.expanduser("~/.config/eww/lyrics-toggle.sh")
    art_size = 76
    state = {
        "player": "",
        "status": "",
        "title": "Press play to start",
        "artist": "",
        "album": "",
        "art_url": "",
        "pos": 0.0,
        "length": 0.0,
        "pixbuf": None,
        "seeking": False,
        "alive": True,
        "timer_id": None,
    }

    def fmt_time(sec):
        s = max(0, int(sec))
        return f"{s // 60}:{s % 60:02d}"

    def load_pixbuf(path):
        try:
            pb = GdkPixbuf.Pixbuf.new_from_file(path)
            w, h = pb.get_width(), pb.get_height()
            side = min(w, h)
            if side <= 0:
                return None
            x = (w - side) // 2
            y = (h - side) // 2
            cropped = pb.new_subpixbuf(x, y, side, side)
            return cropped.scale_simple(art_size, art_size, GdkPixbuf.InterpType.BILINEAR)
        except Exception:
            return None

    def resolve_art_path(url):
        if not url:
            return fallback_art
        if url.startswith("file://"):
            p = urllib.parse.unquote(url[7:])
            return p if os.path.isfile(p) else fallback_art
        h = hashlib.md5(url.encode("utf-8", "replace")).hexdigest()[:8]
        dest = f"/tmp/am-art-{h}.jpg"
        try:
            if not (os.path.exists(dest) and os.path.getsize(dest) > 0):
                req = urllib.request.Request(url, headers={"User-Agent": "waybar-music/1.0"})
                with urllib.request.urlopen(req, timeout=6) as r:
                    data = r.read()
                tmp = dest + ".tmp"
                with open(tmp, "wb") as f:
                    f.write(data)
                os.replace(tmp, dest)
            if os.path.exists(dest) and os.path.getsize(dest) > 0:
                return dest
        except Exception:
            pass
        return fallback_art

    def pick_player():
        rc, out, _ = run_cmd(["playerctl", "-l"], timeout=2)
        if rc != 0 or not out.strip():
            return ""
        chosen = ""
        for p in out.splitlines():
            p = p.strip()
            if not p or not player_re.search(p):
                continue
            _, st, _ = run_cmd(["playerctl", "-p", p, "status"], timeout=2)
            if st.strip() == "Playing":
                return p
            if not chosen:
                chosen = p
        return chosen

    def fetch_snapshot():
        pl = pick_player()
        if not pl:
            return {
                "player": "",
                "status": "",
                "title": "Press play to start",
                "artist": "",
                "album": "",
                "art_url": "",
                "pos": 0.0,
                "length": 0.0,
            }
        sep = "\x1f"
        fmt = sep.join(["{{status}}", "{{title}}", "{{artist}}", "{{album}}", "{{mpris:artUrl}}", "{{mpris:length}}"])
        rc, meta, _ = run_cmd(["playerctl", "-p", pl, "metadata", "--format", fmt], timeout=2)
        parts = meta.rstrip("\n").split(sep) if rc == 0 and meta else []
        parts += [""] * max(0, 6 - len(parts))
        st, title, artist, album, art_url, length_us = parts[:6]
        _, pos_s, _ = run_cmd(["playerctl", "-p", pl, "position"], timeout=2)
        try:
            pos = float(pos_s.strip()) if pos_s.strip() else 0.0
        except ValueError:
            pos = 0.0
        try:
            length = float(length_us.strip()) / 1_000_000.0 if length_us.strip() else 0.0
        except ValueError:
            length = 0.0
        if not st or st == "Stopped":
            pl = ""
        return {
            "player": pl,
            "status": st,
            "title": title or "Press play to start",
            "artist": artist,
            "album": album,
            "art_url": art_url,
            "pos": pos,
            "length": length,
        }

    # --- UI ---
    top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    top.get_style_context().add_class("music-top")
    card.pack_start(top, False, False, 0)

    art_area = Gtk.DrawingArea()
    art_area.set_size_request(art_size, art_size)
    art_area.set_valign(Gtk.Align.CENTER)
    state["pixbuf"] = load_pixbuf(fallback_art)

    def on_draw_art(_widget, cr):
        _cairo_rounded_rect(cr, 0, 0, art_size, art_size, 14)
        cr.clip()
        pb = state["pixbuf"]
        if pb is not None:
            Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
            cr.paint()
        else:
            cr.set_source_rgba(0.55, 0.73, 0.94, 0.35)
            cr.paint()
        return False

    art_area.connect("draw", on_draw_art)
    top.pack_start(art_area, False, False, 0)

    info_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    info_box.set_valign(Gtk.Align.CENTER)
    info_box.set_hexpand(True)
    top.pack_start(info_box, True, True, 0)

    title_lbl = Gtk.Label(label="Press play to start")
    title_lbl.get_style_context().add_class("music-title")
    title_lbl.set_xalign(0.0)
    title_lbl.set_ellipsize(3)  # Pango.EllipsizeMode.END
    title_lbl.set_max_width_chars(24)
    info_box.pack_start(title_lbl, False, False, 0)

    artist_lbl = Gtk.Label(label="")
    artist_lbl.get_style_context().add_class("music-artist")
    artist_lbl.set_xalign(0.0)
    artist_lbl.set_ellipsize(3)
    artist_lbl.set_max_width_chars(26)
    info_box.pack_start(artist_lbl, False, False, 0)

    album_lbl = Gtk.Label(label="")
    album_lbl.get_style_context().add_class("music-album")
    album_lbl.set_xalign(0.0)
    album_lbl.set_ellipsize(3)
    album_lbl.set_max_width_chars(26)
    info_box.pack_start(album_lbl, False, False, 0)

    # Progress bar + timestamps
    prog_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
    prog_box.set_margin_start(4)
    prog_box.set_margin_end(4)
    prog_box.set_margin_top(6)
    card.pack_start(prog_box, False, False, 0)

    scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 0.5)
    scale.set_draw_value(False)
    scale.set_sensitive(False)
    prog_box.pack_start(scale, False, False, 0)

    time_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
    elapsed_lbl = Gtk.Label(label="0:00")
    elapsed_lbl.get_style_context().add_class("music-time")
    total_lbl = Gtk.Label(label="0:00")
    total_lbl.get_style_context().add_class("music-time")
    time_row.pack_start(elapsed_lbl, False, False, 0)
    time_row.pack_end(total_lbl, False, False, 0)
    prog_box.pack_start(time_row, False, False, 0)

    # Controls row
    ctrl_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    ctrl_row.set_halign(Gtk.Align.CENTER)
    ctrl_row.set_margin_top(6)
    ctrl_row.set_margin_bottom(4)
    card.pack_start(ctrl_row, False, False, 0)

    prev_btn = Gtk.Button(label="\uf048")
    prev_btn.get_style_context().add_class("music-ctrl")
    play_btn = Gtk.Button(label="\uf04b")
    play_btn.get_style_context().add_class("music-ctrl")
    play_btn.get_style_context().add_class("primary")
    next_btn = Gtk.Button(label="\uf051")
    next_btn.get_style_context().add_class("music-ctrl")
    ctrl_row.pack_start(prev_btn, False, False, 0)
    ctrl_row.pack_start(play_btn, False, False, 0)
    ctrl_row.pack_start(next_btn, False, False, 0)

    card.pack_start(make_sep(), False, False, 0)

    # Bottom actions
    action_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    action_row.set_homogeneous(True)
    action_row.set_margin_start(4)
    action_row.set_margin_end(4)
    action_row.set_margin_bottom(2)
    card.pack_start(action_row, False, False, 0)

    open_btn = Gtk.Button(label="󰖟  Open Player")
    open_btn.get_style_context().add_class("music-action")
    lyrics_btn = Gtk.Button(label="󰲸  Lyrics")
    lyrics_btn.get_style_context().add_class("music-action")
    action_row.pack_start(open_btn, True, True, 0)
    action_row.pack_start(lyrics_btn, True, True, 0)

    def apply_snapshot(snap):
        if not state["alive"]:
            return False
        prev_art = state["art_url"]
        state.update(snap)
        title_lbl.set_text(snap["title"])
        artist_lbl.set_text(snap["artist"])
        artist_lbl.set_visible(bool(snap["artist"]))
        album_lbl.set_text(snap["album"])
        album_lbl.set_visible(bool(snap["album"]))
        play_btn.set_label("\uf04c" if snap["status"] == "Playing" else "\uf04b")
        has_len = snap["length"] > 0 and bool(snap["player"])
        scale.set_sensitive(has_len)
        elapsed_lbl.set_text(fmt_time(snap["pos"]) if has_len else "0:00")
        total_lbl.set_text(fmt_time(snap["length"]) if has_len else "0:00")
        if not state["seeking"]:
            pct = (snap["pos"] / snap["length"] * 100.0) if has_len else 0.0
            state["seeking"] = True
            scale.set_value(max(0.0, min(100.0, pct)))
            state["seeking"] = False
        if snap["art_url"] != prev_art:
            def art_worker(url):
                path = resolve_art_path(url)
                pb = load_pixbuf(path)
                if pb is not None and state["alive"]:
                    def set_pb():
                        if state["alive"] and state["art_url"] == url:
                            state["pixbuf"] = pb
                            art_area.queue_draw()
                        return False
                    GLib.idle_add(set_pb)
            threading.Thread(target=art_worker, args=(snap["art_url"],), daemon=True).start()
        return False

    def refresh():
        if not state["alive"]:
            return False
        def worker():
            snap = fetch_snapshot()
            GLib.idle_add(apply_snapshot, snap)
        threading.Thread(target=worker, daemon=True).start()
        return True

    def on_seek(_scale, _scroll, value):
        if state["seeking"] or not state["player"] or state["length"] <= 0:
            return False
        target = max(0.0, min(state["length"], (value / 100.0) * state["length"]))
        elapsed_lbl.set_text(fmt_time(target))
        pl = state["player"]
        threading.Thread(
            target=lambda: run_cmd(["playerctl", "-p", pl, "position", f"{target:.1f}"], timeout=2),
            daemon=True,
        ).start()
        return False

    def run_action(cmd):
        def worker():
            run_cmd([music_script, cmd], timeout=3)
            time.sleep(0.18)
            if state["alive"]:
                snap = fetch_snapshot()
                GLib.idle_add(apply_snapshot, snap)
        threading.Thread(target=worker, daemon=True).start()

    scale.connect("change-value", on_seek)
    prev_btn.connect("clicked", lambda *_a: run_action("prev"))
    play_btn.connect("clicked", lambda *_a: run_action("toggle"))
    next_btn.connect("clicked", lambda *_a: run_action("next"))

    def on_open(_b):
        spawn_detached([music_script, "open"])
        quit_app()

    def on_lyrics(_b):
        spawn_detached([lyrics_script])
        quit_app()

    open_btn.connect("clicked", on_open)
    lyrics_btn.connect("clicked", on_lyrics)

    def on_destroy(*_a):
        state["alive"] = False
        if state["timer_id"] is not None:
            GLib.source_remove(state["timer_id"])
            state["timer_id"] = None

    card.connect("destroy", on_destroy)

    refresh()
    state["timer_id"] = GLib.timeout_add(1000, refresh)


def main():
    modes = ("power", "bluetooth", "wifi", "sound", "brightness", "weather", "control", "system", "music")
    if len(sys.argv) != 2 or sys.argv[1] not in modes:
        print(f"Usage: dropdown.py <{'|'.join(modes)}>", file=sys.stderr)
        sys.exit(2)

    mode = sys.argv[1]
    handle_single_instance(mode)

    def quit_app(*_args):
        cleanup_state()
        Gtk.main_quit()

    signal.signal(signal.SIGTERM, quit_app)
    signal.signal(signal.SIGINT, quit_app)

    widths = {
        "power": 195,
        "bluetooth": 285,
        "wifi": 300,
        "sound": 300,
        "brightness": 270,
        "weather": 340,
        "control": 350,
        "system": 384,
        "music": 340,
    }
    card_width = widths[mode]
    margin_right = get_right_margin(card_width)

    provider = Gtk.CssProvider()
    provider.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(),
        provider,
        Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
    )

    win = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
    win.set_name("backdrop")
    win.set_app_paintable(True)
    screen = win.get_screen()
    visual = screen.get_rgba_visual()
    if visual is not None:
        win.set_visual(visual)

    GtkLayerShell.init_for_window(win)
    GtkLayerShell.set_layer(win, GtkLayerShell.Layer.TOP)
    GtkLayerShell.set_namespace(win, "waybar-dropdown")
    # Respect Waybar's exclusive zone so y=0 starts directly below the bar
    GtkLayerShell.set_exclusive_zone(win, 0)
    GtkLayerShell.set_anchor(win, GtkLayerShell.Edge.TOP, True)
    GtkLayerShell.set_anchor(win, GtkLayerShell.Edge.BOTTOM, True)
    GtkLayerShell.set_anchor(win, GtkLayerShell.Edge.LEFT, True)
    GtkLayerShell.set_anchor(win, GtkLayerShell.Edge.RIGHT, True)
    GtkLayerShell.set_keyboard_mode(win, GtkLayerShell.KeyboardMode.EXCLUSIVE)

    overlay = Gtk.EventBox()
    overlay.set_visible_window(False)
    win.add(overlay)

    outer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
    outer.set_halign(Gtk.Align.END)
    outer.set_valign(Gtk.Align.START)
    outer.set_margin_top(6)
    outer.set_margin_end(margin_right)
    overlay.add(outer)

    card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    card.set_name("card")
    card.set_size_request(card_width, -1)
    outer.pack_start(card, False, False, 0)

    def on_key(_w, event):
        if event.keyval == Gdk.KEY_Escape:
            quit_app()
            return True
        return False

    def on_backdrop_click(_w, event):
        alloc = card.get_allocation()
        if not (
            alloc.x <= event.x <= alloc.x + alloc.width
            and alloc.y <= event.y <= alloc.y + alloc.height
        ):
            quit_app()
            return True
        return False

    win.connect("key-press-event", on_key)
    win.connect("destroy", lambda *_a: cleanup_state())
    overlay.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
    overlay.connect("button-press-event", on_backdrop_click)

    if mode == "power":
        build_power_menu(card, quit_app)
    elif mode == "bluetooth":
        build_bluetooth_menu(card, quit_app)
    elif mode == "wifi":
        build_wifi_menu(card, quit_app)
    elif mode == "sound":
        build_sound_menu(card, quit_app)
    elif mode == "weather":
        build_weather_menu(card, quit_app)
    elif mode == "control":
        build_control_menu(card, quit_app)
    elif mode == "system":
        build_system_menu(card, quit_app)
    elif mode == "music":
        build_music_menu(card, quit_app)
    else:
        build_brightness_menu(card, quit_app)

    win.show_all()
    Gtk.main()
    cleanup_state()


if __name__ == "__main__":
    main()
