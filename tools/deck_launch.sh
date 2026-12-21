#!/bin/bash
# Agent GFx bench launcher - runs the suite detached so SSH drops can't kill it.
pkill -f deck_suite.py 2>/dev/null; pkill -f cp2077_bench.py 2>/dev/null; sleep 1
: > /home/deck/bench/results.jsonl
cd /home/deck/bench
INH=""
if systemd-inhibit --what=idle:sleep --why=bench --mode=block true 2>/dev/null; then
  INH="systemd-inhibit --what=idle:sleep --why=AgentGFx-bench --mode=block"
  echo "idle-inhibit: ARMED"
else
  echo "idle-inhibit: unavailable (back-to-back runs keep Deck busy)"
fi
setsid nohup $INH python3 /home/deck/bench/suite.py > /home/deck/bench/suite.log 2>&1 </dev/null &
echo "launched pid $!"
sleep 3
echo "--- suite.log head ---"; cat /home/deck/bench/suite.log
echo "--- procs ---"; pgrep -a -f 'suite.py|Cyberpunk2077' | head
