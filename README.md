# dotfiles

Personal Arch Linux + Hyprland (Lua config) + fish dotfiles repository.
All files are plain copies (no symlinks, no GNU Stow, no bare repo).

## Contents

- `.config/hypr/` — Hyprland Lua config, wallpaper script, `hyprpaper.conf`
- `.config/waybar/` — Waybar config, stylesheet, and helper scripts
- `.config/eww/` — Eww widgets (`music`, `lyrics`, `splash`), scripts, and `lyrics.py`
- `.config/rofi/` — Rofi `.rasi` themes
- `.config/fish/` — `config.fish` (`functions/` and `conf.d/` included; `fish_history` and `fish_variables` excluded)
- `.config/kitty/`, `.config/ghostty/`, `.config/mako/`, `.config/qt6ct/` — app configs
- `.config/btop/btop.conf`, `.config/starship.toml`
- `.config/gtk-3.0/settings.ini`, `.config/gtk-4.0/settings.ini`
- `.gitconfig` — Git config (uses `gh auth git-credential`; no tokens stored)
- `system/etc/` — World-readable system config mirrors (`sddm.conf.d`, `sysctl.d/20-quiet-console.conf`, `tmpfiles.d`, `pacman.conf`, `mkinitcpio.conf`)
- `system/sddm-theme-pill-login/` — SDDM `pill-login` theme source (without `background.jpg`)
- `packages/native.txt` — Explicitly installed native packages (`pacman -Qqen`)
- `packages/aur.txt` — Explicitly installed AUR/foreign packages (`pacman -Qqem`)
- `wallpapers.txt` — Names and sizes of wallpapers from `~/Pictures/Wallpapers` (images not included)

### Excluded intentionally

- Secrets and credentials (`~/.ssh`, `~/.gnupg`, `~/.config/gh`, `.env`, tokens, keys, Wi-Fi passwords)
- Browser and editor data, shell histories, caches, `.local/share`, `.local/state`, `/tmp`
- Existing `.git` folders inside `~/.config/hypr` (including nested `hypr/.git`) and `~/.config/waybar`
- `*.bak` files, files over 5 MB, and wallpapers
- `~/pill-login/background.jpg` (2.9 MB) — supply your own background image when installing the SDDM theme

## Scripts

### `sync.sh`
Re-copies the tracked configs from the live system into this repository using Python (`rsync` is not installed on this machine). It only **reads** from the system and **writes** inside `~/dotfiles`, excluding `.git`, `*.bak`, `fish_history`, `fish_variables`, symlinks, `background.jpg`, and files over 5 MB. It also regenerates `packages/native.txt`, `packages/aur.txt`, and `wallpapers.txt`.

### `install.sh`
Copies repo configs back into `$HOME`. Before overwriting any existing file, it copies the original to `~/.dotfiles-backup/<timestamp>/` and logs every action. It never runs `sudo`; it prints the `sudo` commands for `system/` files so you can review and run them manually.

## Restoring on a fresh Arch install

1. Install native packages:
   ```sh
   sudo pacman -S --needed - < packages/native.txt
   ```
2. Install an AUR helper (e.g. `yay`) and install AUR packages:
   ```sh
   yay -S --needed - < packages/aur.txt
   ```
3. Restore home configs (with automatic backups):
   ```sh
   ./install.sh
   ```
4. Review and run the `sudo` commands printed by `install.sh` to install `system/` files.
5. Copy a `background.jpg` into `/usr/share/sddm/themes/pill-login/background.jpg` (the theme background is not stored in this repo).
6. Wallpapers are not included; see `wallpapers.txt` for the file list.

## Updating the repo later (fish)

```fish
~/dotfiles/sync.sh
cd ~/dotfiles
git add -A
git commit -m "Update dotfiles"
git push
```
