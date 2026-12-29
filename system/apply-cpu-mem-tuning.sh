#!/usr/bin/env bash
set -euo pipefail

if [ "$EUID" -ne 0 ]; then
  echo "Run with: sudo bash $0" >&2
  exit 1
fi

SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/etc"

echo "==> Installing earlyoom and thermald"
pacman -S --needed --noconfirm earlyoom thermald

echo "==> Installing sysctl, zram, tmpfiles, earlyoom, and tuned configs"
install -Dm644 "$SRC_DIR/systemd/zram-generator.conf" /etc/systemd/zram-generator.conf
install -Dm644 "$SRC_DIR/sysctl.d/99-laptop-tuning.conf" /etc/sysctl.d/99-laptop-tuning.conf
install -Dm644 "$SRC_DIR/tmpfiles.d/99-cpu-mem-tuning.conf" /etc/tmpfiles.d/99-cpu-mem-tuning.conf
install -Dm644 "$SRC_DIR/default/earlyoom" /etc/default/earlyoom
install -Dm644 "$SRC_DIR/tuned/profiles/laptop-balanced-ac/tuned.conf" /etc/tuned/profiles/laptop-balanced-ac/tuned.conf
install -Dm644 "$SRC_DIR/tuned/profiles/laptop-balanced-battery/tuned.conf" /etc/tuned/profiles/laptop-balanced-battery/tuned.conf
install -Dm644 "$SRC_DIR/tuned/ppd.conf" /etc/tuned/ppd.conf

echo "==> Applying sysctl and tmpfiles immediately"
sysctl --system >/dev/null
systemd-tmpfiles --create /etc/tmpfiles.d/99-cpu-mem-tuning.conf

echo "==> Resizing zram0 (only if safe in RAM)"
systemctl daemon-reload
swap_used_kb=$(awk '$1=="/dev/zram0"{print $4}' /proc/swaps || echo 0)
mem_avail_kb=$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)
if [ "${mem_avail_kb:-0}" -gt $(( ${swap_used_kb:-0} + 524288 )) ]; then
  swapoff /dev/zram0 || true
  systemctl restart systemd-zram-setup@zram0.service
else
  echo "    Skipping live zram resize (low free RAM); will apply on reboot."
fi

echo "==> Enabling earlyoom, thermald, and reloading tuned"
systemctl enable --now earlyoom.service thermald.service
systemctl restart tuned.service tuned-ppd.service

echo "==> Verification"
zramctl
sysctl vm.swappiness vm.vfs_cache_pressure vm.watermark_boost_factor vm.watermark_scale_factor vm.compaction_proactiveness vm.dirty_background_bytes vm.dirty_bytes kernel.nmi_watchdog kernel.sched_autogroup_enabled
echo "THP enabled: $(cat /sys/kernel/mm/transparent_hugepage/enabled)"
echo "THP defrag:  $(cat /sys/kernel/mm/transparent_hugepage/defrag)"
echo "hwp_dynamic_boost: $(cat /sys/devices/system/cpu/intel_pstate/hwp_dynamic_boost)"
echo "max_perf_pct:      $(cat /sys/devices/system/cpu/intel_pstate/max_perf_pct)"
echo "EPP:               $(cat /sys/devices/system/cpu/cpu0/cpufreq/energy_performance_preference)"
tuned-adm active
systemctl is-active earlyoom thermald tuned tuned-ppd
echo "==> Done!"
