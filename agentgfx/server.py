"""FastAPI server + REST API for the Linux dashboard."""
from __future__ import annotations

import json
import logging
import threading
import time
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import config, cs2, presentmon
from .agent import Sentinel
from .optimizer import AutoOptimizer, QuickBenchResult
from .settings import settings

log = logging.getLogger("agentgfx.linux.server")
STATIC = config.STATIC_DIR

_sentinel: Optional[Sentinel] = None
_bench_thread: Optional[threading.Thread] = None


def get_sentinel() -> Sentinel:
    global _sentinel
    if _sentinel is None:
        _sentinel = Sentinel()
    return _sentinel


# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------
class AgentBody(BaseModel):
    enabled: Optional[bool] = None

class AdvancedBody(BaseModel):
    on: bool
    acknowledge: bool = False

class ManualBody(BaseModel):
    mode: Optional[str] = None
    target_fps: Optional[int] = None
    render_scale: Optional[float] = None
    shader_quality: Optional[float] = None
    post_passes: Optional[int] = None
    vsync: Optional[bool] = None

class ShaderBody(BaseModel):
    action: str = "start"
    duration: float = 0.0
    window: bool = False
    quality: Optional[float] = None
    scale: Optional[float] = None
    post_passes: Optional[int] = None
    fps_cap: Optional[int] = None

class BenchBody(BaseModel):
    duration: float = 20.0
    target_fps: Optional[int] = None
    start_quality: float = 1.0

class OptimizeBody(BaseModel):
    quick: bool = True
    duration: float = 5.0

class FanCurveBody(BaseModel):
    points: list[list[int]]

class SettingsBody(BaseModel):
    start_with_system: Optional[bool] = None
    start_minimized: Optional[bool] = None
    open_dashboard_on_start: Optional[bool] = None
    advanced: Optional[bool] = None
    acknowledge: bool = False
    target_fps: Optional[int] = None
    model: Optional[str] = None
    icon: Optional[str] = None


def create_app(sentinel: Optional[Sentinel] = None) -> FastAPI:
    global _sentinel
    if sentinel is not None:
        _sentinel = sentinel
    app = FastAPI(title=config.APP_NAME, version=config.APP_VERSION)

    @app.middleware("http")
    async def _revalidate_static(request, call_next):
        """Make browsers revalidate assets instead of trusting a heuristic cache."""
        resp = await call_next(request)
        if request.url.path.startswith("/static/"):
            resp.headers["Cache-Control"] = "no-cache"
        return resp

    if STATIC.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")

    @app.get("/", response_class=HTMLResponse)
    def index():
        idx = STATIC / "index.html"
        if idx.exists():
            return HTMLResponse(idx.read_text(encoding="utf-8"))
        return HTMLResponse("<h1>Agent GFx</h1><p>UI missing.</p>")

    def _proof_payload():
        """Measured-proof bundle produced by tools/build_proof.py."""
        p = STATIC / "proof.json"
        if not p.exists():
            return {"available": False, "reason": "run tools/build_proof.py"}
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            data["available"] = True
            return data
        except Exception as exc:  # corrupt file should not take the page down
            log.warning("proof.json unreadable: %s", exc)
            return {"available": False, "reason": str(exc)}

    @app.get("/api/proof")
    def api_proof():
        return JSONResponse(_proof_payload())

    @app.get("/proof.json")
    def proof_json():
        """Same bundle, at the path showcase.html fetches when it is not inlined."""
        return JSONResponse(_proof_payload())

    @app.get("/showcase", response_class=HTMLResponse)
    def showcase():
        page = STATIC / "showcase.html"
        if not page.exists():
            return HTMLResponse("<h1>Agent GFx</h1><p>Showcase missing.</p>")
        html = page.read_text(encoding="utf-8")
        # Inline the measured data so the page is self-contained when hosted
        # statically (portfolio mirror, screenshot exports) and still live when
        # served by the app (it also polls /api/snapshot for the live chart).
        try:
            blob = json.dumps(_proof_payload(), separators=(",", ":"))
        except Exception:
            blob = "null"
        return HTMLResponse(html.replace("/*__PROOF_JSON__*/null", blob, 1))

    @app.get("/health")
    def health():
        return {"ok": True, "app": config.APP_NAME, "ts": time.time()}

    @app.get("/metrics")
    def metrics():
        from fastapi import Response
        from prometheus_client import Gauge, CollectorRegistry, generate_latest
        registry = CollectorRegistry()
        m = {
            "gpu_temp_c": Gauge("agentgfx_gpu_temp_c", "GPU temperature Celsius", registry=registry),
            "gpu_power_w": Gauge("agentgfx_gpu_power_w", "GPU power draw Watts", registry=registry),
            "gpu_fan_pct": Gauge("agentgfx_gpu_fan_pct", "GPU fan speed percent", registry=registry),
            "gpu_util_pct": Gauge("agentgfx_gpu_util_pct", "GPU utilization percent", registry=registry),
            "gpu_vram_used_mb": Gauge("agentgfx_gpu_vram_used_mb", "VRAM used MB", registry=registry),
            "gpu_vram_total_mb": Gauge("agentgfx_gpu_vram_total_mb", "VRAM total MB", registry=registry),
            "agent_enabled": Gauge("agentgfx_agent_enabled", "Agent enabled (1/0)", registry=registry),
            "agent_mode": Gauge("agentgfx_agent_mode", "Agent mode (0=max_fps,1=balanced,2=cool,3=quiet)", registry=registry),
        }
        s = get_sentinel()
        t = s.telemetry[-1] if s.telemetry else {}
        m["gpu_temp_c"].set(t.get("temp_c", 0))
        m["gpu_power_w"].set(t.get("power_w", 0))
        m["gpu_fan_pct"].set(t.get("fan_pct", 0))
        m["gpu_util_pct"].set(t.get("gpu_util_pct", 0))
        m["gpu_vram_used_mb"].set(t.get("vram_used_mb", 0))
        m["gpu_vram_total_mb"].set(t.get("vram_total_mb", 0))
        m["agent_enabled"].set(1 if s.enabled else 0)
        m["agent_mode"].set({"max_fps": 0, "balanced": 1, "cool": 2, "quiet": 3}.get(s.decision.mode, 1))
        return Response(content=generate_latest(registry).decode(), media_type="text/plain; version=0.0.4")

    @app.get("/api/snapshot")
    def snapshot(history_s: int = 120):
        return get_sentinel().snapshot(history_s=history_s)

    @app.get("/api/controls")
    def controls():
        s = get_sentinel()
        return {"surface": s.gpu.control_surface(),
                "advanced": s.advanced,
                "allow_power": s.allow_power,
                "allow_fan": s.allow_fan,
                "allow_clocks": s.allow_clocks}

    @app.get("/api/fan-curve")
    def fan_curve_get():
        s = get_sentinel()
        return s.gpu.get_fan_curve()

    @app.post("/api/fan-curve")
    def fan_curve_set(body: FanCurveBody):
        s = get_sentinel()
        if not s.advanced:
            raise HTTPException(428, "advanced mode required")
        return s.gpu.set_fan_curve(body.points)

    @app.post("/api/agent")
    def set_agent(body: AgentBody):
        s = get_sentinel()
        if body.enabled is not None:
            s.set_enabled(body.enabled)
        return {"ok": True, "enabled": s.enabled}

    @app.post("/api/advanced")
    def set_advanced(body: AdvancedBody):
        s = get_sentinel()
        res = s.set_advanced(body.on, acknowledged=body.acknowledge)
        if not res.get("ok"):
            return JSONResponse(status_code=428, content=res)
        return res

    @app.post("/api/manual")
    def set_manual(body: ManualBody):
        s = get_sentinel()
        kw = {k: v for k, v in body.model_dump().items() if v is not None}
        return s.set_manual(**kw)

    @app.post("/api/shader")
    def shader(body: ShaderBody):
        s = get_sentinel()
        if body.action == "stop":
            return s.stop_shader()
        return s.start_shader(duration=body.duration, window=body.window,
                              quality=body.quality, scale=body.scale,
                              post_passes=body.post_passes, fps_cap=body.fps_cap)

    @app.post("/api/bench")
    def bench(body: BenchBody):
        global _bench_thread
        s = get_sentinel()
        if s.bench and s.bench.get("running"):
            return {"ok": False, "error": "benchmark already running"}
        s.bench = {"running": True, "started": time.time()}

        def _run():
            try:
                s.run_comparison(duration=body.duration,
                                 start_quality=body.start_quality,
                                 target_fps=body.target_fps)
            except Exception as exc:
                s.bench = {"running": False, "error": str(exc)}
                s.log("bench", f"error: {exc}")

        _bench_thread = threading.Thread(target=_run, name="bench", daemon=True)
        _bench_thread.start()
        return {"ok": True, "started": True}

    @app.get("/api/bench")
    def bench_status():
        s = get_sentinel()
        return getattr(s, "bench", None) or {"running": False, "steps": []}

    @app.post("/api/optimize")
    def optimize_run(body: OptimizeBody):
        s = get_sentinel()
        if not hasattr(s, "_optimizer"):
            s._optimizer = AutoOptimizer(s)
        if s._optimizer.running:
            return {"ok": False, "error": "optimization already running", "running": True}
        try:
            result = s._optimizer.optimize(quick=body.quick, duration=body.duration)
            return {"ok": True, "result": result.to_dict()}
        except Exception as exc:
            log.error("optimize failed: %s", exc)
            return {"ok": False, "error": str(exc)}

    @app.get("/api/optimize")
    def optimize_detect():
        s = get_sentinel()
        if not hasattr(s, "_optimizer"):
            s._optimizer = AutoOptimizer(s)
        return s._optimizer.detect()

    @app.get("/api/optimize/last")
    def optimize_last():
        s = get_sentinel()
        if not hasattr(s, "_optimizer"):
            s._optimizer = AutoOptimizer(s)
        res = s._optimizer.get_last_result()
        if res:
            return {"ok": True, "result": res.to_dict()}
        return {"ok": True, "result": None}

    @app.post("/api/settings")
    def update_settings(body: SettingsBody):
        s = get_sentinel()
        kw = {}
        if body.start_minimized is not None:
            kw["start_minimized"] = body.start_minimized
        if body.open_dashboard_on_start is not None:
            kw["open_dashboard_on_start"] = body.open_dashboard_on_start
        if body.target_fps is not None:
            kw["target_fps"] = body.target_fps
        if body.start_with_system is not None:
            kw["start_with_system"] = body.start_with_system
        if body.advanced is not None:
            res = s.set_advanced(body.advanced, acknowledged=body.acknowledge)
            if not res.get("ok"):
                return JSONResponse(status_code=428, content=res)
            kw["advanced"] = s.advanced
        if body.model:
            s.supervisor.model = body.model
            s.supervisor.resolve(force=True)
            kw["model"] = body.model
        if body.icon:
            from .icons import NAMES
            if body.icon in NAMES:
                kw["icon"] = body.icon
        settings.update(**kw)
        return {"ok": True, "settings": settings.as_dict()}

    @app.get("/api/settings")
    def get_settings():
        s = get_sentinel()
        data = settings.as_dict()
        data["advanced"] = s.advanced
        data["app"] = config.APP_NAME
        data["version"] = config.APP_VERSION
        data["tagline"] = config.APP_TAGLINE
        data["advanced_warning"] = config.ADVANCED_WARNING
        from .icons import NAMES
        data["icon"] = settings.get("icon", config.ICON_DEFAULT)
        data["icon_choices"] = NAMES
        return data

    @app.on_event("shutdown")
    def _shutdown():
        try:
            get_sentinel().stop()
        except Exception:
            pass

    return app


app = create_app()