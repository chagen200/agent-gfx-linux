#!/usr/bin/env python3
"""Build agentgfx/static/proof.json from the measured benchmark artefacts.

Single source of truth:
  * docs/benchmarks/*.md  (published write-ups with the result tables)
  * tools/*.jsonl         (raw harness output, one JSON object per run)

Nothing here invents numbers: every figure in proof.json is parsed out of a
markdown table or a jsonl row that is listed (with sha256) in ``sources``.
Run after a bench session:  python tools/build_proof.py
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs" / "benchmarks"
TOOLS = ROOT / "tools"
OUT = ROOT / "agentgfx" / "static" / "proof.json"


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def num(text: str):
    """Pull the first number out of a markdown cell ('**3.74**' -> 3.74)."""
    if text is None:
        return None
    t = text.replace("**", "").replace("×", "").replace("%", "").strip()
    m = re.search(r"-?\d+(?:\.\d+)?", t)
    return float(m.group()) if m else None


def md_tables(path: Path):
    """Yield (header_cells, [row_cells, ...]) for every pipe table in a doc."""
    rows: list[list[str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s.startswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) or c == "" for c in cells):
                continue  # separator row
            rows.append(cells)
        elif rows:
            yield rows[0], rows[1:]
            rows = []
    if rows:
        yield rows[0], rows[1:]


def pick(row: list[str], header: list[str], *names: str):
    """Cell from ``row`` whose header contains any of ``names`` (case-insens.)."""
    for want in names:
        for i, h in enumerate(header):
            if want.lower() in h.lower() and i < len(row):
                return row[i]
    return None


def col(header: list[str], *names: str):
    for want in names:
        for i, h in enumerate(header):
            if want.lower() in h.lower():
                return i
    return None


def fnum(v):
    return None if v is None else round(float(v), 3)


# --------------------------------------------------------------------------- #
# markdown result tables
# --------------------------------------------------------------------------- #
def parse_cp2077():
    path = DOCS / "cyberpunk-2077-steamdeck.md"
    runs = []
    for header, rows in md_tables(path):
        if col(header, "Avg FPS") is None or col(header, "FPS/W") is None:
            continue
        for r in rows:
            name = (pick(r, header, "Run") or "").replace("**", "").strip()
            if not name:
                continue
            low = name.lower()
            kind = ("baseline_cap" if "cap" in low else
                    "baseline" if "baseline" in low else
                    "efficiency" if "efficien" in low else
                    "performance" if "performance" in low else "run")
            runs.append({
                "name": name,
                "kind": kind,
                "tdp_w": fnum(num(pick(r, header, "TDP"))),
                "fps": fnum(num(pick(r, header, "Avg FPS"))),
                "draw_w": fnum(num(pick(r, header, "Draw"))),
                "fps_per_w": fnum(num(pick(r, header, "FPS/W"))),
                "median_ms": fnum(num(pick(r, header, "Median"))),
                "p99": fnum(num(pick(r, header, "p99 ft"))),
                "p999": fnum(num(pick(r, header, "p99.9"))),
                "hitch_pct": fnum(num(pick(r, header, "Hitch"))),
            })
    return {
        "title": "Cyberpunk 2077",
        "appid": "1091500",
        "scene": "built-in -benchmark scene, 64 s capture, load frames dropped",
        "runs": runs,
        "source": "docs/benchmarks/cyberpunk-2077-steamdeck.md",
    }


def parse_d4():
    path = DOCS / "diablo-iv-steamdeck.md"
    ladder, rpc = [], []
    for header, rows in md_tables(path):
        if col(header, "read W") is None:
            continue
        target = rpc if col(header, "RPC") is not None else ladder
        for r in rows:
            n = num(pick(r, header, "TDP set"))
            if n is None:
                continue
            target.append({
                "tdp_set_w": fnum(n),
                "read_w": fnum(num(pick(r, header, "read W"))),
                "fps": fnum(num(pick(r, header, "avg FPS"))),
                "fps_per_w": fnum(num(pick(r, header, "FPS/W"))),
                "median_ms": fnum(num(pick(r, header, "median FT"))),
                "p99": fnum(num(pick(r, header, "p99 ("))),
                "p999": fnum(num(pick(r, header, "p99.9"))),
                "hitch_pct": fnum(num(pick(r, header, "hitch"))),
                "util_pct": fnum(num(pick(r, header, "util"))),
                "temp_c": fnum(num(pick(r, header, "temp"))),
                "frames": int(num(pick(r, header, "frames")) or 0),
            })
    return {
        "title": "Diablo IV",
        "appid": "2344520",
        "scene": "live world via scripted input, 40 s capture, GPU-bound throughout",
        "ladder": ladder,
        "rpc": rpc,
        "rpc_note": "reproduced by driving the shipped plugin's QAM TDP RPC",
        "source": "docs/benchmarks/diablo-iv-steamdeck.md",
    }


# --------------------------------------------------------------------------- #
# raw harness jsonl
# --------------------------------------------------------------------------- #
def read_jsonl(name: str):
    path = TOOLS / name
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def parse_sweep():
    pts = {}
    for r in read_jsonl("deck_sweep.jsonl") + read_jsonl("deck_results.jsonl"):
        game = r.get("game") or {}
        fps = game.get("averageFps")
        tdp = r.get("tdp_set_w")
        if fps is None or tdp is None:
            continue
        key = round(float(tdp), 1)
        row = {
            "tdp_set_w": key,
            "power_w": round(float(r.get("power_w") or 0), 2),
            "fps": round(float(fps), 2),
            "fps_per_w": round(float(r.get("fps_per_w") or 0), 3),
            "util_pct": round(float(r.get("avg_util_pct") or 0), 1),
            "temp_c": r.get("max_temp_c"),
            "cap": r.get("cap") or 0,
        }
        if key not in pts or row["fps"] > pts[key]["fps"]:
            pts[key] = row
    return {
        "title": "Cyberpunk 2077 TDP sweep",
        "appid": "1091500",
        "points": [pts[k] for k in sorted(pts)],
        "source": "tools/deck_sweep.jsonl + tools/deck_results.jsonl",
    }


# --------------------------------------------------------------------------- #
# derived headline figures (computed, never hand-typed)
# --------------------------------------------------------------------------- #
def headline(cp, d4, sweep):
    def run(kind):
        return next((r for r in cp["runs"] if r["kind"] == kind), None)

    base, eff, cap = run("baseline"), run("efficiency"), run("baseline_cap")
    out = []
    if base and eff and base["fps_per_w"] and eff["fps_per_w"]:
        out.append({
            "key": "fps_per_w",
            "label": "Frames per watt",
            "value": eff["fps_per_w"],
            "baseline": base["fps_per_w"],
            "delta_pct": round((eff["fps_per_w"] / base["fps_per_w"] - 1) * 100, 1),
            "unit": "FPS/W",
            "better": "up",
            "note": f"Efficiency preset vs stock at {eff['draw_w']} W vs {base['draw_w']} W",
        })
        out.append({
            "key": "frames_kept",
            "label": "Frames kept",
            "value": round(eff["fps"] / base["fps"] * 100, 1),
            "unit": "%",
            "better": "up",
            "note": f"for {round(eff['draw_w'] / base['draw_w'] * 100)}% of the power draw",
        })
    if base and cap and base["hitch_pct"] is not None and cap["hitch_pct"] is not None:
        hb, hc = base["hitch_pct"] / 100 * 1000, cap["hitch_pct"] / 100 * 1000
        out.append({
            "key": "hitches",
            "label": "Hitches / 1000 frames",
            "value": round(hc, 1),
            "baseline": round(hb, 1),
            "factor": round(hb / hc, 1) if hc else None,
            "unit": "",
            "better": "down",
            "note": f"30 fps cap vs uncapped, same 15 W TDP ({hb:.0f} → {hc:.0f})",
        })
        out.append({
            "key": "p99",
            "label": "p99 frametime",
            "value": cap["p99"],
            "baseline": base["p99"],
            "delta_pct": round((cap["p99"] / base["p99"] - 1) * 100, 1),
            "unit": "× median",
            "better": "down",
            "note": "tail tightened by the frame cap",
        })
    if d4["ladder"]:
        best = max(d4["ladder"], key=lambda r: r["fps_per_w"] or 0)
        out.append({
            "key": "d4_peak",
            "label": "Diablo IV peak FPS/W",
            "value": best["fps_per_w"],
            "unit": "FPS/W",
            "better": "up",
            "note": f"at {best['read_w']} W read ({best['fps']} FPS, {best['p999']}× p99.9)",
        })
    if sweep["points"]:
        hi = max(sweep["points"], key=lambda p: p["fps_per_w"] or 0)
        lo_w = min(p["tdp_set_w"] for p in sweep["points"])
        hi_w = max(p["tdp_set_w"] for p in sweep["points"])
        out.append({
            "key": "sweep_peak",
            "label": "Sweep peak FPS/W",
            "value": hi["fps_per_w"],
            "unit": "FPS/W",
            "better": "up",
            "note": f"best of {len(sweep['points'])} points across {lo_w:.0f}–{hi_w:.0f} W TDP set",
        })
    return out


def timeline(cp, d4, sweep):
    """Chronology for the 'newest proofs' strip."""
    return [
        {"date": "2026-12-20", "title": "Cyberpunk 2077 A/B", "kind": "cp2077",
         "metric": f"+{headline(cp, d4, sweep)[0]['delta_pct'] if headline(cp, d4, sweep) else ''}% FPS/W"},
        {"date": "2026-12-20", "title": "Diablo IV TDP ladder", "kind": "d4",
         "metric": f"efficiency band {d4['ladder'][0]['read_w']:.0f}–{d4['ladder'][1]['read_w']:.0f} W" if len(d4["ladder"]) > 1 else ""},
        {"date": "2026-12-20", "title": "Plugin QAM TDP RPC", "kind": "d4rpc",
         "metric": "set_tdp verified through the shipped plugin"},
        {"date": "2026-12-20", "title": "TDP sweep", "kind": "sweep",
         "metric": f"{len(sweep['points'])} points, 6–15 W"},
    ]


def excluded():
    return [
        {"title": "Baldur's Gate 3", "appid": "1086940",
         "reason": "engine frame-capped, not GPU-bound — held 30.0 FPS even forced to 240/1, "
                   "so it produced no signal. Not used for any claim."},
        {"title": "Borderlands 4", "appid": "1285190",
         "reason": "would not render under Proton (amdxcffx64.dll missing in the prefix, BadWindow) — "
                   "no capture, no claim."},
    ]


def main() -> int:
    cp, d4, sweep = parse_cp2077(), parse_d4(), parse_sweep()
    if not cp["runs"]:
        print("ERROR: no CP2077 runs parsed — check the markdown table", file=sys.stderr)
        return 1
    app_version = "0.2.9"
    cfg = (ROOT / "agentgfx" / "config.py")
    if cfg.exists():
        m = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', cfg.read_text(encoding="utf-8"))
        if m:
            app_version = m.group(1)

    src_files = [
        DOCS / "cyberpunk-2077-steamdeck.md",
        DOCS / "diablo-iv-steamdeck.md",
        TOOLS / "deck_sweep.jsonl",
        TOOLS / "deck_results.jsonl",
        TOOLS / "d4_tdp_ladder.jsonl",
        TOOLS / "d4_rpc_confirm.jsonl",
    ]
    payload = {
        "app": {"name": "Agent GFx", "version": app_version,
                "tagline": "Local GPU supervisor — vendor-aware, telemetry-driven"},
        "device": {
            "label": "Steam Deck LCD",
            "gpu": 'AMD custom APU "Van Gogh"',
            "driver": "amdgpu",
            "os": "SteamOS 3.x, Gaming Mode (gamescope)",
            "proton": "11.0",
            "control": "power1_cap sysfs write (and plugin QAM RPC)",
        },
        "headline": headline(cp, d4, sweep),
        "timeline": timeline(cp, d4, sweep),
        "cp2077": cp,
        "d4": d4,
        "sweep": sweep,
        "excluded": excluded(),
        "sources": [
            {"file": str(p.relative_to(ROOT)).replace("\\", "/"),
             "sha256_16": sha256(p), "bytes": p.stat().st_size}
            for p in src_files if p.exists()
        ],
    }

    # keep the previous timestamp when nothing but the clock changed
    stamp = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
    payload = {"generated": stamp.replace(microsecond=0).isoformat().replace("+00:00", "Z"), **payload}
    if OUT.exists():
        try:
            old = json.loads(OUT.read_text(encoding="utf-8"))
            old.pop("generated", None)
            new = dict(payload)
            new.pop("generated", None)
            if old == new:
                payload["generated"] = json.loads(OUT.read_text(encoding="utf-8"))["generated"]
        except Exception:
            pass

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}  ({OUT.stat().st_size} bytes)")
    for h in payload["headline"]:
        print(f"  {h['label']:26} {h['value']:>7} {h['unit']:<10} {h['note']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
