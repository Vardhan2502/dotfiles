#!/usr/bin/env bash
set -euo pipefail

# Sync dotfiles from the live system into this repo (read-only on system, write-only inside repo).
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ "$SCRIPT_DIR" == "/" || "$SCRIPT_DIR" == "$HOME" ]]; then
  echo "Refusing to sync into unsafe directory: $SCRIPT_DIR" >&2
  exit 1
fi

export DOTFILES_REPO="$SCRIPT_DIR"

python3 - <<'PY'
import fnmatch
import os
import shutil
import stat
import sys
from pathlib import Path

HOME = Path.home()
REPO = Path(os.environ["DOTFILES_REPO"]).resolve()
MAX_SIZE = 5 * 1024 * 1024  # 5 MiB

EXCLUDE_DIRS = {".git", "__pycache__", "node_modules"}
EXCLUDE_FILES = {"*.bak", "fish_history", "fish_variables", "*.pyc", ".env", ".env.*"}

def is_excluded_file(name: str, extra_excludes=()) -> bool:
    for pat in (*EXCLUDE_FILES, *extra_excludes):
        if fnmatch.fnmatch(name, pat):
            return True
    return False

def copy_file(src: Path, dst: Path, require_world_readable: bool = False):
    if src.is_symlink():
        print(f"SKIP symlink: {src} -> {os.readlink(src)}")
        return
    if not src.exists():
        print(f"MISSING: {src}")
        return
    st = src.lstat()
    if not stat.S_ISREG(st.st_mode):
        print(f"SKIP non-regular: {src}")
        return
    if require_world_readable and not (st.st_mode & stat.S_IROTH):
        print(f"SKIP not world-readable: {src}")
        return
    if st.st_size > MAX_SIZE:
        print(f"SKIP >5MB ({st.st_size} bytes): {src}")
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)

def copy_tree(src: Path, dst: Path, extra_excludes=(), require_world_readable: bool = False):
    if src.is_symlink():
        print(f"SKIP symlink: {src} -> {os.readlink(src)}")
        return
    if not src.exists():
        print(f"MISSING: {src}")
        return
    dst.mkdir(parents=True, exist_ok=True)
    for root, dirs, files in os.walk(src, followlinks=False):
        root_path = Path(root)
        # Filter excluded directories and symlinked directories in-place
        kept_dirs = []
        for d in sorted(dirs):
            dp = root_path / d
            if d in EXCLUDE_DIRS:
                continue
            if dp.is_symlink():
                print(f"SKIP symlink dir: {dp} -> {os.readlink(dp)}")
                continue
            kept_dirs.append(d)
        dirs[:] = kept_dirs

        rel = root_path.relative_to(src)
        target_dir = dst / rel
        target_dir.mkdir(parents=True, exist_ok=True)
        for f in sorted(files):
            if is_excluded_file(f, extra_excludes):
                continue
            copy_file(root_path / f, target_dir / f, require_world_readable=require_world_readable)

# Clean managed target subdirectories inside repo only
for sub in (REPO / ".config", REPO / "system", REPO / "packages"):
    if sub.exists():
        shutil.rmtree(sub)
    sub.mkdir(parents=True, exist_ok=True)

# Home configs (dirs)
HOME_DIRS = [
    ".config/hypr",
    ".config/waybar",
    ".config/eww",
    ".config/rofi",
    ".config/kitty",
    ".config/ghostty",
    ".config/swaync",
    ".config/mako",
    ".config/fastfetch",
    ".config/qt6ct",
    ".config/autostart",
]
for rel in HOME_DIRS:
    copy_tree(HOME / rel, REPO / rel)

# Fish (config.fish, functions, conf.d only)
for rel in (".config/fish/config.fish",):
    copy_file(HOME / rel, REPO / rel)
for rel in (".config/fish/functions", ".config/fish/conf.d"):
    copy_tree(HOME / rel, REPO / rel)

# Single home config files
HOME_FILES = [
    ".config/starship.toml",
    ".config/btop/btop.conf",
    ".config/gtk-3.0/settings.ini",
    ".config/gtk-4.0/settings.ini",
    ".gitconfig",
]
for rel in HOME_FILES:
    copy_file(HOME / rel, REPO / rel)

# System configs (world-readable only)
SYSTEM_DIRS = [
    "/etc/sddm.conf.d",
    "/etc/systemd/journald.conf.d",
    "/etc/tmpfiles.d",
]
for sp in SYSTEM_DIRS:
    copy_tree(Path(sp), REPO / "system" / sp.lstrip("/"), require_world_readable=True)

SYSTEM_FILES = [
    "/etc/sysctl.d/20-quiet-console.conf",
    "/etc/sysctl.d/99-laptop-tuning.conf",
    "/etc/pacman.conf",
    "/etc/mkinitcpio.conf",
]
for sp in SYSTEM_FILES:
    copy_file(Path(sp), REPO / "system" / sp.lstrip("/"), require_world_readable=True)

# SDDM theme source (excluding background.jpg)
copy_tree(
    HOME / "pill-login",
    REPO / "system" / "sddm-theme-pill-login",
    extra_excludes=("background.jpg",),
)

print("Sync of files complete.")
PY

# Package lists (read-only pacman queries)
pacman -Qqen > "$SCRIPT_DIR/packages/native.txt"
pacman -Qqem > "$SCRIPT_DIR/packages/aur.txt"

# Wallpaper inventory (names and sizes only; images excluded)
if [[ -d "$HOME/Pictures/Wallpapers" ]]; then
  ls -lh "$HOME/Pictures/Wallpapers" | awk 'NR>1 {print $5 "\t" $9}' > "$SCRIPT_DIR/wallpapers.txt"
else
  echo "MISSING: $HOME/Pictures/Wallpapers" >&2
fi

echo "Updated packages/native.txt, packages/aur.txt, and wallpapers.txt."
