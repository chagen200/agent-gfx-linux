#!/usr/bin/env python3
"""Agent GFx - force BG3 into an uncapped, GPU-bound, input-free AAA workload.

BG3's frame cap is the RefreshRateNumerator/Denominator ratio (60/1 by default);
there is no separate vsync key. We set the ratio high (= uncapped) and push the
quality ints to Ultra so the main-menu scene actually stresses the APU -- giving
the TDP ladder room to move FPS. Edits graphicSettings.lsx in place (keeps a .bak).
"""
import os
import re
import shutil

F = ("/home/deck/.local/share/Larian Studios/Baldur's Gate 3/"
     "graphicSettings.lsx")
WANT = {
    "RefreshRateNumerator": "240",   # 240/1 = effectively uncapped
    "RefreshRateDenominator": "1",
    "FogQuality": "3",
    "CloudsQuality": "3",
    "TextureDetail": "3",
    "TerrainTextureDetail": "3",
    "ShadowQuality": "3",
    "ModelDetail": "3",
    "DetailDistance": "3",
    "InstanceDistance": "3",
    "AnimationLODDetail": "3",
    "TextureFiltering": "4",
    "ScreenWidth": "1280",
    "ScreenHeight": "800",
    "FSR2Mode": "0",
}

src = open(F).read()
if not os.path.exists(F + ".bak"):
    shutil.copy2(F, F + ".bak")


def repl(m):
    block = m.group(0)
    km = re.search(r'id="MapKey"[^>]*value="([^"]+)"', block)
    if km and km.group(1) in WANT:
        block = re.sub(r'(id="Value"[^>]*value=")[^"]*(")',
                       r'\g<1>%s\g<2>' % WANT[km.group(1)], block)
    return block


out = re.sub(r'<node id="ConfigEntry">.*?</node>', repl, src, flags=re.S)
open(F, "w").write(out)

print("[bg3-uncap] wrote", F, "bytes=%d" % len(out))
for k in ("RefreshRateNumerator", "RefreshRateDenominator", "FogQuality",
          "TextureDetail", "ShadowQuality", "ModelDetail", "DetailDistance",
          "InstanceDistance", "AnimationLODDetail", "TextureFiltering",
          "ScreenWidth", "ScreenHeight", "FSR2Mode"):
    m = re.search(r'id="MapKey"[^>]*value="%s"/>\s*<attribute id="Type"[^>]*/>'
                  r'\s*<attribute id="Value"[^>]*value="([^"]+)"' % re.escape(k), out)
    print("  %-24s = %s" % (k, m.group(1) if m else "?"))
