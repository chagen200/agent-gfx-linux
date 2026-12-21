#!/usr/bin/env bash
# Agent GFx - DETACHABLE title-sweep launcher (run ON the Deck as root).
#
# Why this exists: a per-point sweep takes minutes (game launch + dwell + analyze),
# so a sweep launched straight over SSH dies the moment that session ends. The old
# behaviour killed the run after ~2 points AND skipped the suite's rail-restore
# footer, leaving the power rail off its 15 W default (seen at 11 W).
#
# This wrapper fixes both:
#   1) runs the suite detached via setsid so an SSH drop cannot SIGHUP it,
#   2) restores the rail on ANY exit (trap EXIT) -- independent of the suite's own footer,
#   3) holds the anti-idle/sleep inhibitor for the whole run.
#
# Export your T2_* env (T2_APPID / T2_EXE / T2_DWELL / T2_ANALYZE / T2_RESULTS /
# T2_UEINI / T2_PRELAUNCH) first, then:
#   title_sweep_launch.sh <suite.py> <logfile> [watts ...]
#   e.g. title_sweep_launch.sh /home/deck/bench/title2_suite.py \
#            /home/deck/bench/bg3_sweep.log 7 9 11 13 15
#
# It runs in the FOREGROUND of this wrapper on purpose: the wrapper itself is what you
# detach from the SSH side (`ssh deck 'setsid nohup title_sweep_launch.sh ... &'`).
set -u
SUITE="${1:?usage: title_sweep_launch.sh <suite.py> <logfile> [watts...]}"; shift
LOG="${1:?usage: title_sweep_launch.sh <suite.py> <logfile> [watts...]}"; shift
RAIL=/sys/class/drm/card0/device/hwmon/hwmon6/power1_cap
DEFAULT=15000000

INH=""
command -v systemd-inhibit >/dev/null 2>&1 && \
  INH="systemd-inhibit --what=idle:sleep --why=AgentGFx-sweep --mode=block"

restore() {
  cur="$(cat "$RAIL" 2>/dev/null || echo)"
  if [ "$cur" != "$DEFAULT" ] && [ -w "$RAIL" ]; then
    echo "$DEFAULT" > "$RAIL" 2>/dev/null && echo "[launch] rail restored -> $DEFAULT" || true
  fi
}
trap restore EXIT INT TERM HUP

# Kill any stale instance of THIS title first so it can't fight for the GPU.
case "${T2_EXE:-}" in
  *bg3*)  pkill -9 -f 'bin/bg3' 2>/dev/null || true ;;
  *Borderlands*) pkill -9 -f 'Borderlands' 2>/dev/null || true ;;
esac
sleep 1

echo "[launch] suite=$SUITE log=$LOG watts=[$*] inhibit='${INH:-none}' rail_before=$(cat "$RAIL" 2>/dev/null)"
# setsid -> own session, immune to the launcher's SIGHUP; tee keeps a live log.
$INH setsid bash -c "python3 '$SUITE' $* 2>&1 | tee '$LOG'; echo \"=== SWEEP EXIT \${PIPESTATUS[0]} ===\""
rc=$?
echo "[launch] wrapper exit rc=$rc rail_after=$(cat "$RAIL" 2>/dev/null)"
exit $rc
