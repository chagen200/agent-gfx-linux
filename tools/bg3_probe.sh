#!/bin/bash
# Native-Linux AAA probe: launch Baldur's Gate 3 (DRM-free, no Proton) as `deck`
# under gamescope with MangoHud logging. Detached by caller via `setsid -f`.
G="/home/deck/.steam/steam/steamapps/common/Baldurs Gate 3"
cd "$G" || exit 1
exec runuser -u deck -- env \
  HOME=/home/deck \
  XDG_RUNTIME_DIR=/run/user/1000 \
  WAYLAND_DISPLAY=gamescope-0 \
  DISPLAY=:0 \
  MANGOHUD=1 \
  SteamAppId=1086940 \
  SteamGameId=1086940 \
  LD_LIBRARY_PATH="$G/bin" \
  "$G/bin/bg3" "$@"
