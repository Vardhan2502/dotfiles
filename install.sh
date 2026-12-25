#!/usr/bin/env bash
set -euo pipefail

# Copy dotfiles from this repo back to $HOME without blindly overwriting.
# Any existing destination is backed up to ~/.dotfiles-backup/<timestamp>/ first.
# Does NOT run sudo; prints exact sudo commands for system/ files instead.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TIMESTAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP_DIR="$HOME/.dotfiles-backup/$TIMESTAMP"

copy_with_backup() {
  local src="$1"
  local rel="$2"
  local dst="$HOME/$rel"

  if [[ -e "$dst" || -L "$dst" ]]; then
    mkdir -p "$BACKUP_DIR/$(dirname "$rel")"
    cp -a "$dst" "$BACKUP_DIR/$rel"
    echo "BACKUP: $dst -> $BACKUP_DIR/$rel"
  fi

  mkdir -p "$(dirname "$dst")"
  cp -a "$src" "$dst"
  echo "COPY:   $src -> $dst"
}

echo "Restoring home configs from $SCRIPT_DIR to $HOME"
echo "Backups (if any) will be saved to: $BACKUP_DIR"
echo

if [[ -d "$SCRIPT_DIR/.config" ]]; then
  while IFS= read -r -d '' file; do
    rel="${file#"$SCRIPT_DIR/"}"
    copy_with_backup "$file" "$rel"
  done < <(find "$SCRIPT_DIR/.config" -type f -print0 | sort -z)
fi

if [[ -f "$SCRIPT_DIR/.gitconfig" ]]; then
  copy_with_backup "$SCRIPT_DIR/.gitconfig" ".gitconfig"
fi

echo
echo "Home configs restored."
echo
echo "System files were NOT copied (this script never runs sudo)."
echo "Review and run these commands manually if you want to restore system configs:"
echo
echo "  sudo cp -v \"$SCRIPT_DIR/system/etc/sddm.conf.d/\"* /etc/sddm.conf.d/"
echo "  sudo cp -v \"$SCRIPT_DIR/system/etc/sysctl.d/20-quiet-console.conf\" /etc/sysctl.d/20-quiet-console.conf"
echo "  sudo cp -v \"$SCRIPT_DIR/system/etc/tmpfiles.d/\"* /etc/tmpfiles.d/"
echo "  sudo cp -v \"$SCRIPT_DIR/system/etc/pacman.conf\" /etc/pacman.conf"
echo "  sudo cp -v \"$SCRIPT_DIR/system/etc/mkinitcpio.conf\" /etc/mkinitcpio.conf"
echo "  sudo mkdir -p /usr/share/sddm/themes/pill-login"
echo "  sudo cp -rv \"$SCRIPT_DIR/system/sddm-theme-pill-login/\"* /usr/share/sddm/themes/pill-login/"
echo "  # Then copy your own background.jpg into /usr/share/sddm/themes/pill-login/background.jpg"
echo "  # If you changed mkinitcpio.conf, rebuild initramfs with: sudo mkinitcpio -P"
