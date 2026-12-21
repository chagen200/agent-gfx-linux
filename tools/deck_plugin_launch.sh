#!/bin/bash
# Agent GFx - END-TO-END plugin TDP bench launcher (detached; survives SSH drop).
pkill -f deck_plugin_suite.py 2>/dev/null; pkill -f cp2077_bench.py 2>/dev/null; sleep 1
: > /home/deck/bench/plugin_results.jsonl
cd /home/deck/bench
INH=""
if systemd-inhibit --what=idle:sleep --why=bench --mode=block true 2>/dev/null; then
  INH="systemd-inhibit --what=idle:sleep --why=AgentGFx-pluginbench --mode=block"
  echo "idle-inhibit: ARMED"
else
  echo "idle-inhibit: unavailable (back-to-back runs keep Deck busy)"
fi
setsid nohup $INH python3 /home/deck/bench/plugin_suite.py > /home/deck/bench/plugin_suite.log 2>&1 </dev/null &
echo "launched pid $!"
sleep 3
echo "--- plugin_suite.log head ---"; cat /home/deck/bench/plugin_suite.log
echo "--- procs ---"; pgrep -a -f 'plugin_suite.py|Cyberpunk2077' | head
