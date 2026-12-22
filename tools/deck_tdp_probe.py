import sys, types, os, time, asyncio

# Stub the decky module so the plugin body can be exec'd outside the loader.
m = types.ModuleType("decky")
m.logger = types.SimpleNamespace(info=print, warning=print, error=print)
m.emit = lambda *a, **k: None
sys.modules["decky"] = m

SRC = "/home/deck/homebrew/plugins/AgentGFx/main.py"
src = open(SRC, encoding="utf-8").read()
g = {}
try:
    exec(compile(src, SRC, "exec"), g)
except Exception as e:
    print("EXEC-FAIL:", type(e).__name__, e)
    sys.exit(1)

hw = g["_hwmon"]()
print("hwmon:", hw)
print("_tdp_range (lo,hi,cur):", g["_tdp_range"]())

rail = os.path.join(hw, "power1_cap")


def rd():
    with open(rail) as fh:
        return fh.read().strip()


before = rd()
bmt = os.path.getmtime(rail)
print("rail before:", before, "mtime:", bmt)

TARGET = 12
ok = g["_set_tdp_w"](TARGET)
time.sleep(0.2)
after = rd()
amt = os.path.getmtime(rail)
print(f"_set_tdp_w({TARGET}) -> {ok} | read: {after} | mtime changed: {amt != bmt}")

# Exercise the RPC-level method the QAM button calls.
try:
    res13 = asyncio.run(g["Plugin"]().set_tdp(13))
except Exception as e:
    res13 = f"ERR {type(e).__name__}: {e}"
print("Plugin.set_tdp(13) ->", res13)

# Restore original rail value.
orig_w = int(before) / 1e6
rr = g["_set_tdp_w"](orig_w)
print(f"restore to {orig_w}W -> {rr} | read: {rd()}")

pass_ok = (after == str(TARGET * 1_000_000)) and (rd() == before) and bool(ok)
print("TDP-PATH:", "PASS" if pass_ok else "FAIL")
