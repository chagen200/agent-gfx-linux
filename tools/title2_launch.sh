#!/bin/bash
# Agent GFx - launch the generic SECOND-TITLE sweep (detached, idle-inhibited).
# Same plugin RPC path as the ladder; different game. Default target: Borderlands 4.
# Usage: title2_launch.sh [watts ...]      (default: 10 15)
# Writes /home/deck/bench/title2_results.jsonl + title2_sweep.log.
BENCH=/home/deck/bench
PTS="${*:-10 15}"
: "${T2_APPID:=1285190}"
: "${T2_EXE:=/home/deck/.steam/steam/steamapps/common/Borderlands 4/OakGame/Binaries/Win64/Borderlands4.exe}"
: "${T2_UEINI:=/home/deck/.steam/steam/steamapps/compatdata/1285190/pfx/drive_c/users/steamuser/Documents/My Games/Borderlands 4/Saved/Config}"
: "${T2_DWELL:=210}"
: "${T2_ANALYZE:=60}"
export T2_APPID T2_EXE T2_UEINI T2_DWELL T2_ANALYZE
INH=$(command -v systemd-inhibit || true)
echo "title2 points: $PTS appid=$T2_APPID"
setsid nohup ${INH:+$INH --what=idle:sleep --why=AgentGFx-title2 --mode=block} \
  python3 $BENCH/title2_suite.py $PTS \
  > $BENCH/title2_sweep.log 2>&1 </dev/null &
echo "launched pid $!"
