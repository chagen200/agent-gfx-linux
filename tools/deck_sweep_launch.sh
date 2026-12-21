#!/bin/bash
# Agent GFx - uncapped TDP ladder sweep (plugin RPC), detached; survives SSH drop.
# Usage: sweep_launch.sh [watts ...]   (default: 6 8 10 12 15 18 22 26)
# Writes /home/deck/bench/plugin_sweep.jsonl + plugin_sweep.log.
PTS="${*:-6 8 10 12 15 18 22 26}"
pkill -f deck_plugin_suite.py 2>/dev/null; pkill -f cp2077_bench.py 2>/dev/null; sleep 1
: > /home/deck/bench/plugin_sweep.jsonl
cd /home/deck/bench
INH=""
if systemd-inhibit --what=idle:sleep --why=bench --mode=block true 2>/dev/null; then
  INH="systemd-inhibit --what=idle:sleep --why=AgentGFx-sweep --mode=block"
  echo "idle-inhibit: ARMED"
else
  echo "idle-inhibit: unavailable (back-to-back runs keep Deck busy)"
fi
echo "sweep points: $PTS"
setsid nohup $INH python3 /home/deck/bench/plugin_suite.py $PTS > /home/deck/bench/plugin_sweep.log 2>&1 </dev/null &
echo "launched pid $!"
sleep 3
echo "--- plugin_sweep.log head ---"; cat /home/deck/bench/plugin_sweep.log
echo "--- procs ---"; pgrep -a -f 'plugin_suite.py|Cyberpunk2077' | head
