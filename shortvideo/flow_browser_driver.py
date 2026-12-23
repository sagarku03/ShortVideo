"""Self-contained in-repo Google Flow browser driver via Browser Automation MCP (zero extension popups)."""

from __future__ import annotations

import base64
import concurrent.futures
import json
import mimetypes
import os
import re
import struct
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
FLOW_EXT_DIR = REPO_ROOT / "extensions" / "shortvideo-google-flow"

HELPER_VERSION = 37
AGENT_VERSION = 23

RPC = {
    "CREDITS": "nzlxg",
    "MODELS": "HTrJv",
    "PROJECTS": "UpteDb",
    "PROJECT_CONTENTS": "Zzl0ze",
    "CREATE_PROJECT": "jHPbke",
    "RENAME_PROJECT": "o8DA4",
    "GET_MEDIA": "as29s",
    "VIDEO_STATUS": "jwpduf",
    "GENERATE_IMAGES": "ogiZ0b",
    "UPLOAD": "maseQ",
    "VIDEO_TEXT": "YhhmEf",
    "VIDEO_START": "eb1hJf",
    "VIDEO_START_END": "nprQif",
    "VIDEO_REFERENCES": "MZZa6b",
    "EDIT_VIDEO": "jIps6",
    "UPSCALE_IMAGE": "SPrCad",
    "RENAME_WORKFLOW": "mYWVGd",
    "UPDATE_WORKFLOWS": "pGCYOe",
    "CONCAT": "GjQLTd",
    "CONCAT_STATUS": "IxdSwd",
    "GIF": "QZasKb",
    "CREATE_SCENE": "rqZuUc",
    "EXTEND_VIDEO": "fZytfe",
    "UPSCALE_VIDEO": "p0UkFb",
}

IMAGE_KEYS = {
    "Nano Banana 3": "BELUGA_THINKING_MED",
    "Nano Banana 2.1": "BELUGA",
    "Nano Banana Pro": "GEM_PIX_2",
    "Nano Banana 2 Lite": "HARBOR_SEAL",
}
IMAGE_ASPECTS = {"1:1": 1, "9:16": 2, "16:9": 3, "3:4": 4, "4:3": 5}
IMAGE_QUOTA_CHAIN = ["Nano Banana 2.1", "Nano Banana 2 Lite"]

_QUOTA_ERR_RE = re.compile(
    r"quota|rate\s*limit|resource[_\s-]*exhausted|limit\s*(?:reached|exceeded|hit)|"
    r"daily\s*limit|too\s*many\s*requests|\b429\b|insufficient.*credits|"
    r"credits.*exceeded|out\s*of\s*credits|generation\s*limit|model\s*limit|"
    r"try\s*again\s*later|temporarily\s*unavailable.*model|exceeded.*allowance",
    re.IGNORECASE,
)
_BLOCK_ERR_RE = re.compile(
    r"unusual\s*(?:activity|traffic|behaviou?r|request|usage)|suspicious\s*(?:activity|traffic|request)|"
    r"automated\s*(?:queries|requests|traffic|software|access)|"
    r"(?:browser\s*)?extensions?\s*(?:is|are|may be|might be)?\s*(?:interfering|blocking|not\s*(?:allowed|supported))|"
    r"unsupported\s*(?:browser|extension)|verify\s*(?:that\s*)?(?:you(?:'|’)?re|you\s*are)\s*(?:a\s*)?human|"
    r"not\s*a\s*robot|re-?captcha|captcha|PUBLIC_ERROR_UNUSUAL|UNUSUAL_ACTIVITY|PERMISSION_DENIED",
    re.IGNORECASE,
)

DEFAULT_AGENT_INSTRUCTIONS = (
    "ShortVideo Flow Autopilot Director: Maintain strict 2D flat cartoon comic illustration style "
    "(bold black ink outlines, flat cel-shading, edge-to-edge 3:4 portrait composition with ZERO borders, "
    "NO photorealistic textures, NO 3D CGI). Generate every requested prompt in exact order using "
    "Nano Banana 2.1 (or Nano Banana 2 Lite if quota-limited) without asking follow-up questions."
)

MODELS_GUIDE_MARKDOWN = """# Google Flow Models & Prompt Guide (In-Repo)

## Image Models
- **Nano Banana 2.1** (`BELUGA`): Default for @SochWhatIf 2D flat comic panels (`3:4` edge-to-edge, crisp line art, fast).
- **Nano Banana 2 Lite** (`HARBOR_SEAL`): Automatic fallback when Nano Banana 2.1 hits daily quota/credit limits.
- **Nano Banana Pro** (`GEM_PIX_2`): High-detail option when explicitly requested.
- **Nano Banana 3** (`BELUGA_THINKING_MED`): Heavy thinking model (avoid for bulk Shorts due to tighter quotas).

## Video Models
- **Omni Flash 1.2**: Default 3-15s video model (`360p`/`720p`/`1080p`).
- **Veo 3.1 - Lite**: Lightweight 4/6/8s video model.
"""


def _resolve_browser_mcp_endpoint() -> tuple[str | None, dict[str, str]]:
    """Locate AntiGem's built-in Browser Automation MCP endpoint + device headers."""
    env_url = os.environ.get("ANTIGEM_BROWSER_MCP_URL") or os.environ.get("BROWSER_MCP_URL")
    env_dev = os.environ.get("ANTIGEM_DEVICE_ID") or os.environ.get("X_DEVICE_ID")
    if env_url and env_dev:
        return env_url.strip(), {"X-Device-Id": env_dev.strip()}

    home = Path.home()
    cfg_paths = [
        home / ".gemini" / "config" / "mcp_config.json",
        home / ".gemini" / "antigravity-cli" / "mcp_config.json",
        home / ".gemini" / "antigravity" / "mcp_config.json",
    ]
    for p in cfg_paths:
        if not p.exists():
            continue
        try:
            servers = json.loads(p.read_text(encoding="utf-8")).get("mcpServers") or {}
        except Exception:
            continue
        bm = servers.get("browser_mcp")
        if isinstance(bm, dict) and not bm.get("disabled") and bm.get("serverUrl"):
            hdrs = {str(k): str(v) for k, v in (bm.get("headers") or {}).items()}
            if env_dev and "X-Device-Id" not in hdrs:
                hdrs["X-Device-Id"] = env_dev.strip()
            return str(bm["serverUrl"]).strip(), hdrs
    return None, {}


def is_browser_mcp_available() -> bool:
    url, hdrs = _resolve_browser_mcp_endpoint()
    return bool(url and hdrs.get("X-Device-Id"))


class _BrowserMcpClient:
    """Thread-safe HTTP JSON-RPC client targeting AntiGem's built-in browser_mcp."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tab_locks: dict[str, threading.Lock] = {}
        self._shot_dims: dict[str, tuple[int, int]] = {}
        self._locked_tabs: set[str] = set()
        self._uploads: dict[str, str] = {}
        self._ready_tab: dict[str, Any] | None = None
        self._last_project_id: str | None = None

    def tab_lock(self, tab_id: str) -> threading.Lock:
        with self._lock:
            if tab_id not in self._tab_locks:
                self._tab_locks[tab_id] = threading.Lock()
            return self._tab_locks[tab_id]

    def call_raw(self, tool_name: str, args: dict | None = None, timeout: float = 45.0) -> list[dict]:
        url, hdrs = _resolve_browser_mcp_endpoint()
        if not url or not hdrs.get("X-Device-Id"):
            raise RuntimeError(
                "Browser Automation MCP (browser_mcp) is not active in ~/.gemini/config/mcp_config.json. "
                "Enable App Settings -> MCP -> Presets -> Browser Automation MCP."
            )
        headers = dict(hdrs)
        headers["Content-Type"] = "application/json"
        headers["Accept"] = "application/json, text/event-stream"
        payload = json.dumps({
            "jsonrpc": "2.0",
            "id": int(time.time() * 1000) & 0xFFFFFF,
            "method": "tools/call",
            "params": {"name": tool_name, "arguments": args or {}},
        }).encode("utf-8")
        req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
        data = json.loads(body)
        if data.get("error"):
            err = data["error"]
            raise RuntimeError(err.get("message") if isinstance(err, dict) else str(err))
        res = data.get("result") or {}
        if res.get("isError"):
            txt = " ".join(str(c.get("text", "")) for c in (res.get("content") or []) if isinstance(c, dict))
            raise RuntimeError(txt or f"{tool_name} failed")
        return res.get("content") or []

    def call_text(self, tool_name: str, args: dict | None = None, timeout: float = 45.0) -> str:
        content = self.call_raw(tool_name, args, timeout=timeout)
        return "\n".join(str(c.get("text", "")) for c in content if isinstance(c, dict) and c.get("type") == "text")

    def list_tabs(self) -> list[dict]:
        txt = self.call_text("browser_list_tabs", {})
        try:
            data = json.loads(txt)
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def open_url(self, url: str, new_tab: bool = False, mode: str = "desktop") -> Any:
        return self.call_text("browser_open_url", {"url": url, "new_tab": new_tab, "mode": mode})

    def switch_tab(self, tab_id: str) -> Any:
        return self.call_text("browser_switch_tab", {"tab_id": tab_id})

    def eval_js(self, tab_id: str, script: str, timeout: float = 45.0) -> Any:
        txt = self.call_text("browser_eval_js", {"tab_id": tab_id, "script": script}, timeout=timeout).strip()
        if txt.startswith("JavaScript error:"):
            raise RuntimeError(txt)
        if txt in ("", "undefined", "null"):
            return None
        try:
            return json.loads(txt)
        except Exception:
            return txt

    def screenshot(self, tab_id: str) -> tuple[int, int]:
        content = self.call_raw("browser_computer", {"tab_id": tab_id, "action": "screenshot"}, timeout=30.0)
        w, h = None, None
        for c in content:
            if c.get("type") == "text":
                m = re.search(r"Size\s+(\d+)x(\d+)", str(c.get("text", "")))
                if m:
                    w, h = int(m.group(1)), int(m.group(2))
            elif c.get("type") == "image" and (w is None or h is None):
                try:
                    raw = base64.b64decode(str(c.get("data", ""))[:256])
                    if raw[:4] == b"\x89PNG" and len(raw) >= 24:
                        w, h = struct.unpack(">II", raw[16:24])
                except Exception:
                    pass
        if w and h:
            self._shot_dims[tab_id] = (w, h)
            return w, h
        return self._shot_dims.get(tab_id, (1080, 1091))

    def left_click_frac(self, tab_id: str, fx: float, fy: float, action_summary: str = "Click Flow control") -> str:
        dims = self._shot_dims.get(tab_id)
        if not dims:
            dims = self.screenshot(tab_id)
        w, h = dims
        cx = max(1, min(w - 1, round(float(fx) * w)))
        cy = max(1, min(h - 1, round(float(fy) * h)))
        content = self.call_raw(
            "browser_computer",
            {"tab_id": tab_id, "action": "left_click", "coordinate": [cx, cy], "action_summary": action_summary},
            timeout=30.0,
        )
        txt = "\n".join(str(c.get("text", "")) for c in content if c.get("type") == "text")
        # If viewport zoomed/resized, refresh dims and retry click once cleanly
        if "outside the latest screenshot" in txt:
            m = re.search(r"\((\d+)x(\d+)\)", txt)
            if m:
                self._shot_dims[tab_id] = (int(m.group(1)), int(m.group(2)))
                w, h = self._shot_dims[tab_id]
            else:
                w, h = self.screenshot(tab_id)
            cx = max(1, min(w - 1, round(float(fx) * w)))
            cy = max(1, min(h - 1, round(float(fy) * h)))
            content = self.call_raw(
                "browser_computer",
                {"tab_id": tab_id, "action": "left_click", "coordinate": [cx, cy], "action_summary": action_summary},
                timeout=30.0,
            )
            txt = "\n".join(str(c.get("text", "")) for c in content if c.get("type") == "text")
        return txt

    def press_key(self, tab_id: str, key: str = "Enter") -> str:
        return self.call_text("browser_computer", {"tab_id": tab_id, "action": "key", "text": key}, timeout=20.0)


_BM = _BrowserMcpClient()


def _is_flow_url(url: str | None) -> bool:
    u = str(url or "").lower()
    return "flow.google.com" in u or ("labs.google" in u and "/flow" in u)


def _read_helper_bundle() -> tuple[str, str]:
    comp_p = FLOW_EXT_DIR / "flow_composer_dom_helper.js"
    agent_p = FLOW_EXT_DIR / "flow_agent_dom_helper.js"
    if not comp_p.exists():
        raise FileNotFoundError(f"Bundled Flow helper missing: {comp_p}")
    return comp_p.read_text(encoding="utf-8"), (agent_p.read_text(encoding="utf-8") if agent_p.exists() else "")


def _ensure_helpers(tab_id: str) -> dict:
    st = _BM.eval_js(
        tab_id,
        f"({{ag: !!(window.__agFlow && window.__agFlow.v === {HELPER_VERSION}), "
        f"agA: !!(window.__flowAgent && window.__flowAgent.v === {AGENT_VERSION})}})",
    )
    if isinstance(st, dict) and st.get("ag") and st.get("agA"):
        return st
    comp_js, agent_js = _read_helper_bundle()
    inject = []
    if not (isinstance(st, dict) and st.get("ag")):
        inject.append(comp_js)
    if agent_js and not (isinstance(st, dict) and st.get("agA")):
        inject.append(agent_js)
    if inject:
        _BM.eval_js(
            tab_id,
            "\n".join(inject) + "\n({ag: !!(window.__agFlow), agA: !!(window.__flowAgent)})",
            timeout=30.0,
        )
    return {"ag": True, "agA": bool(agent_js)}


def _js(tab_id: str, expr: str, timeout: float = 30.0) -> Any:
    _ensure_helpers(tab_id)
    return _BM.eval_js(tab_id, f"((s) => ({expr}))(window.__agFlow)", timeout=timeout)


def _agent_js(tab_id: str, expr: str, timeout: float = 30.0) -> Any:
    _ensure_helpers(tab_id)
    return _BM.eval_js(tab_id, f"(async (a) => await ({expr}))(window.__flowAgent)", timeout=timeout)


def _rpc(tab_id: str, rpc_id: str, args_list: list[Any], post: str | None = None, timeout: float = 30.0) -> Any:
    key = str(uuid.uuid4())
    args_json = json.dumps(args_list)
    start = _js(tab_id, f"s.rpcStart({json.dumps(key)}, {json.dumps(rpc_id)}, {json.dumps(args_json)}, {json.dumps(post)})")
    if not isinstance(start, dict) or not start.get("ok"):
        raise RuntimeError(f"Flow helper failed to start RPC {rpc_id}")
    deadline = time.time() + timeout
    while time.time() < deadline:
        res = _js(tab_id, f"s.result({json.dumps(key)})")
        if isinstance(res, dict) and res.get("done"):
            if res.get("error"):
                raise RuntimeError(str(res["error"]))
            return res.get("value")
        time.sleep(0.08)
    raise TimeoutError(f"Timed out waiting for Flow RPC {rpc_id}")


def _wait_for_ui(tab_id: str, timeout: float = 30.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            ui = _js(tab_id, "s.ui()")
            if isinstance(ui, dict) and (ui.get("ready") or ui.get("signIn")):
                return ui
        except Exception:
            pass
        time.sleep(0.25)
    raise TimeoutError("Timed out waiting for Google Flow tab to become ready")


def _ensure_flow_tab(
    project_id: str | None = None,
    new_project: bool = False,
    title: str | None = None,
    switch_active: bool = True,
) -> tuple[str, dict]:
    tabs = _BM.list_tabs()
    flow_tabs = [t for t in tabs if _is_flow_url(t.get("url"))]
    # Prefer an active desktop tab cleanly unzoomed
    tab = next((t for t in flow_tabs if t.get("isActive") and t.get("isDesktopMode")), None) or next(
        (t for t in flow_tabs if t.get("isDesktopMode")), None
    ) or (flow_tabs[0] if flow_tabs else None)
    if tab is None:
        _BM.open_url("https://flow.google.com/", new_tab=False, mode="desktop")
        deadline = time.time() + 25.0
        while time.time() < deadline:
            tabs = _BM.list_tabs()
            flow_tabs = [t for t in tabs if _is_flow_url(t.get("url"))]
            if flow_tabs:
                tab = flow_tabs[0]
                break
            time.sleep(0.4)
        if tab is None:
            raise RuntimeError("Could not open https://flow.google.com/ in AntiGem browser")
    tab_id = str(tab["id"])
    # Ensure desktop viewport without pinch-zoom offset (which breaks browser_computer coordinates)
    if not tab.get("isDesktopMode"):
        _BM.call_text("browser_set_view_mode", {"tab_id": tab_id, "mode": "desktop"})
        time.sleep(0.8)
    try:
        vv_info = _BM.eval_js(tab_id, "({vv: window.visualViewport ? {w: visualViewport.width, ox: visualViewport.offsetLeft, oy: visualViewport.offsetTop} : null, iw: innerWidth})")
        vv = (vv_info or {}).get("vv") or {}
        iw = float((vv_info or {}).get("iw") or 1280)
        if vv and (float(vv.get("w") or iw) < iw * 0.85 or abs(float(vv.get("ox") or 0)) > 5 or abs(float(vv.get("oy") or 0)) > 5):
            cur_url = str(tab.get("url") or "https://flow.google.com/")
            _BM.open_url(cur_url, new_tab=True, mode="desktop")
            time.sleep(1.5)
            new_tabs = [t for t in _BM.list_tabs() if _is_flow_url(t.get("url")) and t.get("id") != tab_id]
            if new_tabs:
                _BM.call_text("browser_close_tab", {"tab_id": tab_id})
                tab = next((t for t in new_tabs if t.get("isActive")), new_tabs[-1])
                tab_id = str(tab["id"])
            _BM._shot_dims.pop(tab_id, None)
    except Exception:
        pass
    if switch_active and not tab.get("isActive"):
        _BM.switch_tab(tab_id)
        time.sleep(0.3)

    ui = _wait_for_ui(tab_id, timeout=25.0)
    if ui.get("signIn") and not ui.get("ready"):
        return tab_id, ui

    # Navigate or create project if needed
    cur_pid = ui.get("projectId")
    if new_project or (not cur_pid and not project_id):
        proj_title = title or time.strftime("ShortVideo %b %d %H:%M")
        created = _rpc(tab_id, RPC["CREATE_PROJECT"], ["projects/*", [None, [proj_title]], [None, 22]], "created")
        target_pid = (created or {}).get("projectId")
        if not target_pid:
            raise RuntimeError("Google Flow did not return a projectId")
        _navigate_project(tab_id, target_pid)
        _BM._shot_dims.pop(tab_id, None)
        ui = _wait_for_ui(tab_id, timeout=25.0)
    elif project_id and project_id != cur_pid:
        _navigate_project(tab_id, project_id)
        _BM._shot_dims.pop(tab_id, None)
        ui = _wait_for_ui(tab_id, timeout=25.0)

    if ui.get("projectId"):
        _BM._last_project_id = ui["projectId"]
    return tab_id, ui


def _navigate_project(tab_id: str, project_id: str, suffix: str = "") -> None:
    target = f"/project/{project_id}{suffix}"
    ui = _js(tab_id, "s.ui()")
    if isinstance(ui, dict) and ui.get("path") == target:
        return
    cur_url = (ui or {}).get("url") or "https://flow.google.com/"
    base = "https://labs.google/fx/tools/flow" if "labs.google/fx/tools/flow" in cur_url else "https://flow.google.com"
    _BM.eval_js(tab_id, f"location.href = {json.dumps(base + target)}; true;")
    deadline = time.time() + 25.0
    while time.time() < deadline:
        time.sleep(0.35)
        try:
            u2 = _js(tab_id, "s.ui()")
            if isinstance(u2, dict) and u2.get("path") == target and u2.get("ready") and (u2.get("prompt") or u2.get("agentOn")):
                return
        except Exception:
            pass
    raise TimeoutError(f"Timed out opening Flow project {project_id}")


def _ensure_standard_mode(tab_id: str) -> dict:
    cur = _js(tab_id, "({agent: s.agentState(), ui: s.ui()})")
    def _ready(st: Any) -> bool:
        if not isinstance(st, dict):
            return False
        ag = st.get("agent") or {}
        ui = st.get("ui") or {}
        return not ag.get("on") and not ui.get("agentOn") and bool(ui.get("prompt")) and bool(ui.get("settingsTrigger"))

    if _ready(cur):
        return cur
    try:
        _agent_js(tab_id, "a.closePanels()")
    except Exception:
        pass
    _js(tab_id, "s.agentOff()")
    _js(tab_id, "s.invalidateSettings()")
    deadline = time.time() + 4.0
    while time.time() < deadline:
        time.sleep(0.15)
        cur = _js(tab_id, "({agent: s.agentState(), ui: s.ui()})")
        if _ready(cur):
            return cur
    return cur or {}


def _apply_standard_settings(
    tab_id: str,
    *,
    video: bool = False,
    model: str = "Nano Banana 2.1",
    aspect: str = "3:4",
    count: int = 1,
    resolution: str | None = None,
    duration: int | None = None,
) -> int | None:
    sub_mode = "frames"
    cache_key = json.dumps([video, model, aspect, resolution, duration, count, sub_mode])
    cached = _js(tab_id, f"s.cachedSettings({json.dumps(cache_key)})")
    if isinstance(cached, dict) and cached.get("matches"):
        return cached.get("cost")

    _js(tab_id, "s.invalidateSettings()")
    ui = _js(tab_id, "s.ui()") or {}
    if not ui.get("settingsOpen"):
        res = _js(tab_id, "s.clickAria('Settings trigger')")
        if not (isinstance(res, dict) and res.get("ok")):
            raise RuntimeError("Flow Settings trigger button was not found")
        deadline = time.time() + 4.0
        while time.time() < deadline:
            if (_js(tab_id, "s.ui()") or {}).get("settingsOpen"):
                break
            time.sleep(0.08)

    def _radio(lbl: str, optional: bool = False) -> bool:
        pat = f"(^|\\s){re.escape(lbl)}( info)?$"
        clicked = _js(tab_id, f"s.clickRadio({json.dumps(pat)})")
        if not (isinstance(clicked, dict) and clicked.get("ok")):
            if optional:
                return False
            raise RuntimeError(f"Flow has no setting: {lbl}")
        dl = time.time() + 3.0
        while time.time() < dl:
            r = _js(tab_id, f"s.radio({json.dumps(pat)})")
            if isinstance(r, dict) and r.get("checked"):
                return True
            time.sleep(0.06)
        return True

    def _model_matches(cur_lbl: str, want: str) -> bool:
        text = str(cur_lbl or "").lower()
        m = str(want or "").lower()
        idx = text.find(m)
        if idx < 0:
            return False
        rest = text[idx + len(m):].lstrip()
        return not rest.startswith(".") and not (rest.startswith("lite") and not m.endswith("lite"))

    cost = None
    try:
        _radio("Video" if video else "Image")
        if video:
            _radio("Frames", optional=True)

        cur_model = (_js(tab_id, "s.modelButton()") or {}).get("label") or ""
        cand_models = (
            ["Omni Flash 1.2", "Omni 1.2 Flash", "Omni Flash"] if "1.2" in model
            else ["Omni 1.1 Flash", "Omni Flash"] if "Omni" in model
            else [model]
        )
        if not any(_model_matches(cur_model, cm) for cm in cand_models):
            if not (_js(tab_id, "s.clickModelButton()") or {}).get("ok"):
                raise RuntimeError("Model selector unavailable")
            dl = time.time() + 3.0
            while time.time() < dl:
                if (_js(tab_id, "s.ui()") or {}).get("menuOpen"):
                    break
                time.sleep(0.06)
            clicked_m = None
            for cm in cand_models:
                if (_js(tab_id, f"s.menuClick({json.dumps(cm)})") or {}).get("ok"):
                    clicked_m = cm
                    break
            if not clicked_m:
                offered = _js(tab_id, "s.menuItems()") or []
                pref = None
                if not video:
                    if "Lite" in model:
                        pref = next((o for o in offered if re.search(r"2\s*lite", o, re.I)), None)
                    elif "2.1" in model:
                        pref = next((o for o in offered if re.search(r"2\.1", o, re.I)), None) or next((o for o in offered if re.search(r"2\s*lite", o, re.I)), None)
                    if not pref and offered:
                        pref = offered[0]
                elif offered:
                    pref = next((o for o in offered if re.search(r"omni.*1\.2", o, re.I)), None) or offered[0]
                if pref:
                    _js(tab_id, f"s.menuClick({json.dumps(pref)})")
                else:
                    _js(tab_id, "s.escape()")

        asp_btn = _js(tab_id, "s.aspectButton()") or {}
        if asp_btn.get("found"):
            if asp_btn.get("ratio") != aspect:
                if not (_js(tab_id, "s.clickAspectButton()") or {}).get("ok"):
                    raise RuntimeError("Aspect ratio selector unavailable")
                dl = time.time() + 3.0
                while time.time() < dl:
                    if (_js(tab_id, "s.ui()") or {}).get("menuOpen"):
                        break
                    time.sleep(0.06)
                if not (_js(tab_id, f"s.clickAspectOption({json.dumps(aspect)})") or {}).get("ok"):
                    raise RuntimeError(f"Flow has no aspect option: {aspect}")
        else:
            if not _radio(aspect, optional=True):
                alias = {"16:9": "Landscape", "9:16": "Portrait", "3:4": "Portrait", "1:1": "Square"}.get(aspect)
                if not alias or not _radio(alias, optional=True):
                    raise RuntimeError(f"Flow has no setting: {aspect}")

        if video:
            if resolution:
                _radio(str(resolution), optional=True)
            if duration is not None:
                _js(tab_id, f"s.setDuration({int(duration)})")
        _radio(f"x{int(count)}", optional=(int(count) == 1))
        cost = (_js(tab_id, "s.cost()") or {}).get("cost")
    finally:
        _js(tab_id, "s.closeSettings()")
        dl = time.time() + 3.0
        while time.time() < dl:
            if not (_js(tab_id, "s.ui()") or {}).get("settingsOpen"):
                break
            time.sleep(0.06)

    cost_js = "null" if cost is None else str(int(cost))
    _js(tab_id, f"s.rememberSettings({json.dumps(cache_key)}, {cost_js})")
    return cost


def _resolve_reference(tab_id: str, project_id: str, value: str) -> str:
    val = str(value or "").strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{20,}", val) and "/" not in val:
        return val
    # Try matching character/asset title inside library first
    if not os.path.exists(os.path.expanduser(val)):
        lib = _rpc(tab_id, RPC["PROJECT_CONTENTS"], [f"projects/{project_id}"], "contents") or []
        clean_name = val.lstrip("@").strip().lower()
        for item in lib:
            if str(item.get("title") or "").strip().lower() == clean_name:
                return str(item["mediaId"])
        raise FileNotFoundError(f"Reference '{val}' not found locally or in Flow project")

    fpath = Path(os.path.expanduser(val)).resolve()
    st = fpath.stat()
    cache_key = f"{project_id}|{fpath}|{st.st_size}|{int(st.st_mtime)}"
    if cache_key in _BM._uploads:
        return _BM._uploads[cache_key]

    b64 = base64.b64encode(fpath.read_bytes()).decode("ascii")
    mime = mimetypes.guess_type(str(fpath))[0] or "image/png"
    mark = (_js(tab_id, "s.capMark()") or {}).get("n", 0)
    prep_key = str(uuid.uuid4())
    _js(tab_id, f"s.uploadPrepareStart({json.dumps(prep_key)}, {json.dumps(fpath.name)}, {json.dumps(mime)}, {json.dumps(b64)})")
    dl = time.time() + 15.0
    prep = None
    while time.time() < dl:
        r = _js(tab_id, f"s.result({json.dumps(prep_key)})")
        if isinstance(r, dict) and r.get("done"):
            if r.get("error"):
                raise RuntimeError(str(r["error"]))
            prep = r.get("value") or {}
            break
        time.sleep(0.08)
    if not (prep and prep.get("injected")):
        # Fallback via browser_mcp native file upload
        _BM.call_raw("browser_upload_file", {"tab_id": tab_id, "paths": [str(fpath)]}, timeout=30.0)
    dl_up = time.time() + 120.0
    while time.time() < dl_up:
        r = _js(tab_id, f"s.uploadsAfter({int(mark)})") or {}
        if r.get("errors"):
            raise RuntimeError("; ".join(str(e) for e in r["errors"]))
        if r.get("ids"):
            mid = str(r["ids"][0])
            _BM._uploads[cache_key] = mid
            return mid
        time.sleep(0.25)
    raise TimeoutError(f"Timed out uploading reference {fpath.name}")


def _attach_reference(tab_id: str, media_id: str, title: str, slot: str | None = None) -> None:
    before = _js(tab_id, "s.chipIds()") or []
    if not slot and media_id in before:
        return
    if slot:
        _js(tab_id, "(s.closeAddMenu(), s.escape())")
        clicked = _js(tab_id, f"s.clickEl(s.byText({json.dumps('^\\s*' + slot + '\\s*$')}))")
        if not (isinstance(clicked, dict) and clicked.get("ok")):
            raise RuntimeError(f"Frame slot unavailable: {slot}")
        dl = time.time() + 5.0
        while time.time() < dl:
            if (_js(tab_id, "s.ui()") or {}).get("pickerOpen"):
                break
            time.sleep(0.08)
    key = str(uuid.uuid4())
    _js(tab_id, f"s.attachStart({json.dumps(key)}, {json.dumps(title)}, {json.dumps(media_id)})")
    try:
        dl = time.time() + 12.0
        res = None
        while time.time() < dl:
            r = _js(tab_id, f"s.result({json.dumps(key)})")
            if isinstance(r, dict) and r.get("done"):
                res = r
                break
            time.sleep(0.08)
        if not (res and isinstance(res.get("value"), dict) and res["value"].get("success")):
            reason = (res or {}).get("error") or ((res or {}).get("value") or {}).get("reason") or "Reference attachment timed out"
            raise RuntimeError(str(reason))
    finally:
        _js(tab_id, "(s.closeAddMenu(), s.escape())")


def _download_media_to_path(tab_id: str, media_id: str, url: str | None, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    last_err = None
    cur_url = url
    for attempt in range(3):
        if not cur_url or attempt > 0:
            try:
                with _BM.tab_lock(tab_id):
                    rec = _rpc(tab_id, RPC["GET_MEDIA"], [media_id], "media") or {}
                cur_url = rec.get("url") or cur_url
            except Exception as exc:
                last_err = exc
        if not cur_url:
            time.sleep(0.4)
            continue
        try:
            req = urllib.request.Request(cur_url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=25) as r:
                raw = r.read()
            if len(raw) > 512:
                out_path.write_bytes(raw)
                return out_path
        except Exception as exc:
            last_err = exc
            if attempt < 2:
                time.sleep(0.4 * (attempt + 1))

    # Authenticated browser fetch fallback (returns base64 data URL)
    if cur_url:
        try:
            js = f"""(async () => {{
              const r = await fetch({json.dumps(cur_url)});
              if (!r.ok) throw new Error('HTTP ' + r.status);
              const blob = await r.blob();
              return await new Promise((res, rej) => {{
                const fr = new FileReader();
                fr.onload = () => res(fr.result);
                fr.onerror = () => rej(fr.error);
                fr.readAsDataURL(blob);
              }});
            }})()"""
            data_url = _BM.eval_js(tab_id, js, timeout=45.0)
            if isinstance(data_url, str) and "," in data_url:
                raw = base64.b64decode(data_url.split(",", 1)[1])
                out_path.write_bytes(raw)
                return out_path
        except Exception as exc:
            last_err = exc

    raise RuntimeError(f"Failed downloading {media_id}: {last_err}")


def _resolve_dest_file(download_folder: str | None, base_name: str) -> Path:
    home = Path.home()
    if download_folder:
        df = str(download_folder).strip()
        if df.startswith("~/"):
            root = home / df[2:]
        elif df.startswith("/"):
            root = Path(df)
        else:
            root = home / df
    else:
        root = home / "flow-media"
    root.mkdir(parents=True, exist_ok=True)
    return root / base_name


def _parallel_download_items(
    tab_id: str,
    items: list[dict],
    download_folder: str | None = None,
    concurrency: int = 8,
) -> list[dict]:
    if not items:
        return []
    results: list[dict | None] = [None] * len(items)

    def _one(idx: int, it: dict) -> dict | None:
        mid = str(it.get("id") or it.get("mediaId") or "")
        url = it.get("url")
        mtype = it.get("type") or "image"
        ext = "mp4" if mtype == "video" else "jpg"
        bname = it.get("name") or f"flow_{mid}.{ext}"
        if not re.search(r"\.[a-z0-9]{2,4}$", bname, re.I):
            bname = f"{bname}.{ext}"
        dest = _resolve_dest_file(download_folder, bname)
        saved = _download_media_to_path(tab_id, mid, url, dest)
        return {"media_id": mid, "type": mtype, "path": str(saved), "title": it.get("title") or "", "filename": bname}

    workers = max(1, min(int(concurrency or 8), len(items), 12))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(_one, i, it): i for i, it in enumerate(items)}
        for fut in concurrent.futures.as_completed(futs):
            i = futs[fut]
            try:
                results[i] = fut.result()
            except Exception as exc:
                results[i] = {"media_id": str(items[i].get("id") or ""), "error": str(exc)}
    return [r for r in results if r is not None]


# ---------------- Job Queue Manager ----------------
_JOBS_LOCK = threading.Lock()
_JOBS: dict[str, dict[str, Any]] = {}
_STANDARD_BLOCKED_UNTIL: float = 0.0


def _make_job(kind: str, mode_used: str, total: int, request_payload: dict) -> dict[str, Any]:
    jid = uuid.uuid4().hex[:8]
    job = {
        "job_id": jid,
        "type": "workflow",
        "kind": kind,
        "mode_used": mode_used,
        "status": "running",
        "stage": "starting",
        "total": total,
        "completed": 0,
        "credits_used": 0,
        "project_id": request_payload.get("project_id"),
        "media_ids": [],
        "files": [],
        "scenes": [],
        "parts": [],
        "total_parts": 0,
        "fallback_job_id": None,
        "fallback_job": None,
        "error": None,
        "_cancel": threading.Event(),
        "_done": threading.Event(),
        "_request": request_payload,
    }
    with _JOBS_LOCK:
        _JOBS[jid] = job
    return job


def _snapshot_job(job: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in job.items() if not k.startswith("_")}


def _submit_single_standard_item(
    tab_id: str,
    project_id: str,
    *,
    prompt: str,
    video: bool,
    model: str,
    aspect: str,
    count: int,
    references: list[str],
    dry_run: bool,
    resolution: str | None = None,
    duration: int | None = None,
    start_frame: str | None = None,
    end_frame: str | None = None,
) -> dict[str, Any]:
    with _BM.tab_lock(tab_id):
        _ensure_helpers(tab_id)
        _ensure_standard_mode(tab_id)
        ref_ids = [_resolve_reference(tab_id, project_id, r) for r in references]
        start_id = _resolve_reference(tab_id, project_id, start_frame) if start_frame else None
        end_id = _resolve_reference(tab_id, project_id, end_frame) if end_frame else None

        _js(tab_id, "s.clearPromptFast()")
        cost = _apply_standard_settings(
            tab_id, video=video, model=model, aspect=aspect, count=count, resolution=resolution, duration=duration
        )
        ins = _js(tab_id, f"s.fastInsertPrompt({json.dumps(prompt)})") or {}
        if not ins.get("success"):
            raise RuntimeError("Flow composer did not accept the prompt")

        if ref_ids or start_id or end_id:
            lib = _rpc(tab_id, RPC["PROJECT_CONTENTS"], [f"projects/{project_id}"], "contents") or []
            names = {str(m["mediaId"]): (m.get("title") or str(m["mediaId"])) for m in lib}
            for rid in ref_ids:
                _attach_reference(tab_id, rid, names.get(rid, rid))
            if start_id:
                _attach_reference(tab_id, start_id, names.get(start_id, start_id), slot="Start")
            if end_id:
                _attach_reference(tab_id, end_id, names.get(end_id, end_id), slot="End")
            _apply_standard_settings(
                tab_id, video=video, model=model, aspect=aspect, count=count, resolution=resolution, duration=duration
            )

        # Build expectation matching flow_composer_dom_helper.js guard
        if not video:
            exp: dict[str, Any] = {
                "count": count,
                "dryRun": dry_run,
                "rpcs": [RPC["GENERATE_IMAGES"]],
                "modelKey": IMAGE_KEYS.get(model, "BELUGA"),
                "aspect": IMAGE_ASPECTS.get(aspect, 4),
                "refs": ref_ids,
            }
        else:
            kind_rpc = (
                RPC["VIDEO_START_END"] if (start_id and end_id)
                else RPC["VIDEO_START"] if start_id
                else RPC["VIDEO_REFERENCES"] if ref_ids
                else RPC["VIDEO_TEXT"]
            )
            exp = {
                "count": count,
                "dryRun": dry_run,
                "rpcs": [kind_rpc],
                "aspect": 1 if aspect == "9:16" else 2,
                "refs": ref_ids or None,
                "start": start_id,
                "end": end_id,
            }

        mark_info = _js(tab_id, f"(s.expect({json.dumps(json.dumps(exp))}), s.capMark())") or {}
        mark_n = int(mark_info.get("n", 0))

        # Wait for Start button to become enabled
        info = None
        dl_btn = time.time() + 10.0
        while time.time() < dl_btn:
            cand = _js(tab_id, "s.submitInfo()")
            if isinstance(cand, dict):
                if cand.get("insufficientCredits"):
                    _js(tab_id, "s.clearExpect()")
                    raise RuntimeError("Insufficient Google Flow credits for this generation")
                if cand.get("canTap") and not cand.get("disabled"):
                    info = cand
                    break
            time.sleep(0.1)
        if not info:
            _js(tab_id, "s.clearExpect()")
            raise RuntimeError("Flow Send button is disabled or unavailable")

        # Trigger real trusted click via browser_mcp
        _BM.left_click_frac(tab_id, float(info["fx"]), float(info["fy"]), action_summary="Submit Flow prompt")
        sent_at = time.time()
        dom_retried = False
        enter_retried = False
        outcome = None
        while time.time() - sent_at < 28.0:
            r = _js(tab_id, f"s.capSent({mark_n})")
            if isinstance(r, dict) and r.get("found"):
                outcome = r
                break
            elapsed = time.time() - sent_at
            if not dom_retried and elapsed >= 2.0:
                dom_retried = True
                info2 = _js(tab_id, "s.submitInfo()")
                if isinstance(info2, dict) and info2.get("canTap") and not info2.get("disabled"):
                    _BM.left_click_frac(tab_id, float(info2["fx"]), float(info2["fy"]), action_summary="Retry Flow submit")
                else:
                    _js(tab_id, "s.clickSubmit()")
            elif not enter_retried and elapsed >= 4.5:
                enter_retried = True
                _BM.press_key(tab_id, "Enter")
            time.sleep(0.2)
        _js(tab_id, "s.clearExpect()")
        _js(tab_id, "s.clearPromptFast()")

        if not outcome:
            # Check visible page error/block toast before raising
            toast = _agent_js(tab_id, "a.blockScan(0)") if FLOW_EXT_DIR.joinpath("flow_agent_dom_helper.js").exists() else None
            if isinstance(toast, dict) and toast.get("hit"):
                raise RuntimeError(str(toast["hit"]))
            raise RuntimeError("Flow did not issue a generation request")
        if outcome.get("blocked") and (outcome.get("problems") or [None])[0] != "dry-run":
            _js(tab_id, "s.invalidateSettings()")
            raise RuntimeError("Request blocked before sending: " + "; ".join(outcome.get("problems") or []))
        if (outcome.get("problems") or [None])[0] == "dry-run":
            return {"dryRun": True, "seq": outcome.get("seq"), "sent": outcome.get("sent"), "cost": cost or 0}
        return {"dryRun": False, "seq": outcome.get("seq"), "cost": cost or 0}


def _collect_standard_result(tab_id: str, seq: int, video: bool, timeout: float = 240.0) -> dict[str, Any]:
    deadline = time.time() + (900.0 if video else timeout)
    while time.time() < deadline:
        r = _js(tab_id, f"s.capResult({int(seq)})")
        if isinstance(r, dict):
            if r.get("lost"):
                raise RuntimeError("Flow page reloaded before reply")
            if r.get("done"):
                if r.get("error"):
                    raise RuntimeError(str(r["error"]))
                return r
        time.sleep(0.6)
    raise TimeoutError("Timed out waiting for Google Flow generation result")


def _run_agent_batch_job(job: dict[str, Any], tab_id: str, project_id: str, items: list[dict], args: dict) -> None:
    try:
        max_per_part = max(1, min(24, int(args.get("max_per_part") or 24)))
        parts_list = [items[i:i + max_per_part] for i in range(0, len(items), max_per_part)]
        job["total_parts"] = len(parts_list)
        job["parts"] = [{"part": i + 1, "count": len(p), "status": "pending"} for i, p in enumerate(parts_list)]
        download_folder = args.get("download_folder")
        conc = int(args.get("download_concurrency") or 8)
        want_download = bool(args.get("download", True))
        custom_instr = args.get("custom_instructions") or DEFAULT_AGENT_INSTRUCTIONS
        model = str(args.get("image_model") or args.get("model") or "Nano Banana 2.1")
        aspect = str(args.get("aspect_ratio") or "3:4")
        video = str(args.get("media_type") or "image").lower() == "video"

        with _BM.tab_lock(tab_id):
            _ensure_helpers(tab_id)
            _agent_js(tab_id, "a.closePanels()")
            _agent_js(tab_id, "a.setAgent(true)")
            time.sleep(0.5)
            cfg_obj = {
                "confirm": "Never",
                "imageModel": model if not video else None,
                "aspect": aspect if not video else None,
                "imageCount": int(args.get("count") or 1),
            }
            _agent_js(tab_id, f"a.configure({json.dumps(cfg_obj)})")
            _agent_js(tab_id, f"a.syncInstructions({json.dumps(custom_instr)})")

        offset = 0
        for p_idx, part_items in enumerate(parts_list):
            if job["_cancel"].is_set():
                job["status"] = "cancelled"
                return
            job["parts"][p_idx]["status"] = "running"
            job["stage"] = f"agent part {p_idx + 1}/{len(parts_list)}"

            before_ids = {str(m["mediaId"]) for m in (_rpc(tab_id, RPC["PROJECT_CONTENTS"], [f"projects/{project_id}"], "contents") or [])}
            lines = [f"{i + 1}. {it['prompt']}" for i, it in enumerate(part_items)]
            batch_prompt = (
                f"Generate {len(part_items)} separate {'videos' if video else '3:4 2D flat comic images'} "
                f"in order using {model}, one per numbered item below:\n\n" + "\n\n".join(lines)
            )
            with _BM.tab_lock(tab_id):
                _agent_js(tab_id, "a.closePanels()")
                _agent_js(tab_id, f"a.fillPrompt({json.dumps(batch_prompt)})")
                time.sleep(0.3)
                pt = _agent_js(tab_id, "a.submitPoint()") or {}
                if pt.get("fx") is not None and pt.get("fy") is not None:
                    _BM.left_click_frac(tab_id, float(pt["fx"]), float(pt["fy"]), action_summary=f"Send Agent Part {p_idx + 1}")
                else:
                    _agent_js(tab_id, "a.clickSubmit()")

            # Monitor until idle & auto-approve cards
            dl = time.time() + int(args.get("part_timeout_sec") or 480)
            while time.time() < dl:
                if job["_cancel"].is_set():
                    job["status"] = "cancelled"
                    return
                try:
                    _agent_js(tab_id, "a.approve()")
                except Exception:
                    pass
                b = _agent_js(tab_id, "a.busy()") or {}
                if not (isinstance(b, dict) and b.get("busy")):
                    cur_items = _rpc(tab_id, RPC["PROJECT_CONTENTS"], [f"projects/{project_id}"], "contents") or []
                    new_items = [m for m in cur_items if str(m.get("mediaId")) not in before_ids and not m.get("pending")]
                    if len(new_items) >= len(part_items):
                        break
                time.sleep(2.5)

            cur_items = _rpc(tab_id, RPC["PROJECT_CONTENTS"], [f"projects/{project_id}"], "contents") or []
            new_items = [m for m in cur_items if str(m.get("mediaId")) not in before_ids]
            if want_download and new_items:
                dl_batch = [
                    {
                        "id": str(m["mediaId"]),
                        "type": m.get("type", "image"),
                        "name": f"{offset + j_idx + 1:03d}_scene.{'mp4' if m.get('type') == 'video' else 'jpg'}",
                        "title": m.get("title", ""),
                    }
                    for j_idx, m in enumerate(new_items)
                ]
                for m in new_items:
                    job["media_ids"].append(str(m["mediaId"]))
                dl_res = _parallel_download_items(tab_id, dl_batch, download_folder=download_folder, concurrency=conc)
                job["files"].extend(dl_res)
                try:
                    from .enforcement_gates import record_flow_provenance

                    ok_dl = [f for f in dl_res if f.get("path") and not f.get("error")]
                    if ok_dl:
                        target_dl_dir = Path(ok_dl[0]["path"]).resolve().parent
                        prov_path = record_flow_provenance(
                            target_dl_dir,
                            ok_dl,
                            job_id=job["job_id"],
                            mode="agent",
                            model=model,
                            source_driver="flow_browser_driver",
                        )
                        job["provenance_manifest_path"] = str(prov_path)
                except Exception:
                    pass
            else:
                for m in new_items:
                    job["media_ids"].append(str(m["mediaId"]))
            offset += len(part_items)
            job["completed"] += len(part_items)
            job["parts"][p_idx]["status"] = "done"

        job["status"] = "done"
        job["stage"] = "done"
    except Exception as exc:
        job["status"] = "failed"
        job["stage"] = "failed"
        job["error"] = f"{exc} — STOPPED cleanly. NEVER invoke AntiGem image-generator subagent."
    finally:
        job["_done"].set()


def _reload_flow_tab_once(tab_id: str) -> None:
    """Single safe reload + helper re-injection when Google Flow composer fails to issue a request."""
    try:
        _BM.eval_js(tab_id, "location.reload(); true;")
        time.sleep(3.5)
        _ensure_helpers(tab_id)
    except Exception:
        pass


def _run_standard_batch_job(job: dict[str, Any], tab_id: str, project_id: str, items: list[dict], args: dict) -> None:
    """True 3-phase parallel Google Flow Standard Mode runner:
    1. Submit ALL batch prompts back-to-back without waiting for image #1 to finish.
    2. Collect ALL in-flight results concurrently (round-robin polling).
    3. Download ALL images in parallel and stamp ``flow_provenance.json`` (SHA-256).
    """
    global _STANDARD_BLOCKED_UNTIL
    try:
        video = str(args.get("media_type") or "image").lower() == "video"
        model = str(args.get("image_model") or args.get("model") or ("Omni Flash 1.2" if video else "Nano Banana 2.1"))
        aspect = str(args.get("aspect_ratio") or ("9:16" if video else "3:4"))
        count = max(1, min(4, int(args.get("count") or 1)))
        dry_run = bool(args.get("dry_run", False))
        want_download = bool(args.get("download", True))
        download_folder = args.get("download_folder")
        conc = int(args.get("download_concurrency") or 8)
        auto_fallback = bool(args.get("auto_fallback", True))
        resolution = args.get("resolution")
        duration = args.get("duration")
        collect_timeout = 900.0 if video else float(args.get("collect_timeout_sec") or 240.0)

        job["scenes"] = [{"index": i, "prompt": it["prompt"], "status": "pending"} for i, it in enumerate(items)]
        dl_queue: list[tuple[int, dict]] = []
        in_flight: list[tuple[int, int, float]] = []  # (idx, seq, deadline)
        reloaded_once = False
        block_reason: str | None = None
        done_indices: set[int] = set()
        failed_indices: dict[int, str] = {}

        # ---------------- Phase 1: Back-to-back submit ALL prompts ----------------
        idx = 0
        while idx < len(items):
            if job["_cancel"].is_set():
                job["status"] = "cancelled"
                return
            it = items[idx]
            job["stage"] = f"submitting {idx + 1}/{len(items)} ({model})"
            try:
                sub = _submit_single_standard_item(
                    tab_id,
                    project_id,
                    prompt=it["prompt"],
                    video=video,
                    model=model,
                    aspect=aspect,
                    count=count,
                    references=list(it.get("references") or []),
                    dry_run=dry_run,
                    resolution=resolution,
                    duration=duration,
                    start_frame=it.get("start_frame"),
                    end_frame=it.get("end_frame"),
                )
                job["credits_used"] += int(sub.get("cost") or 0)
                if sub.get("dryRun"):
                    job["scenes"][idx]["status"] = "dry_run"
                    job["completed"] += 1
                    done_indices.add(idx)
                else:
                    seq_val = int(sub["seq"])
                    job["scenes"][idx]["status"] = "submitted"
                    job["scenes"][idx]["seq"] = seq_val
                    in_flight.append((idx, seq_val, time.time() + collect_timeout))
                idx += 1
            except Exception as exc:
                msg = str(exc)
                is_transient = bool(re.search(r"HTTP 0|Timed out waiting|did not issue a generation request", msg, re.I))
                if is_transient and not reloaded_once and not in_flight:
                    # Single tab reload + composer readiness retry before escalating
                    reloaded_once = True
                    job["stage"] = f"reloading Flow tab after transient composer error ({idx + 1}/{len(items)})"
                    _reload_flow_tab_once(tab_id)
                    continue
                if not video and _QUOTA_ERR_RE.search(msg):
                    try:
                        cur_i = IMAGE_QUOTA_CHAIN.index(model)
                        nxt = IMAGE_QUOTA_CHAIN[cur_i + 1] if cur_i + 1 < len(IMAGE_QUOTA_CHAIN) else None
                    except ValueError:
                        nxt = "Nano Banana 2 Lite" if "lite" not in model.lower() else None
                    if nxt:
                        model = nxt
                        continue
                if auto_fallback and (_BLOCK_ERR_RE.search(msg) or is_transient):
                    block_reason = msg
                    _STANDARD_BLOCKED_UNTIL = time.time() + 900.0
                    break
                job["scenes"][idx]["status"] = "failed"
                job["scenes"][idx]["error"] = msg
                failed_indices[idx] = msg
                idx += 1

        # ---------------- Phase 2: Concurrent round-robin collect ----------------
        if in_flight:
            job["stage"] = f"collecting {len(in_flight)} parallel Flow result(s)"
        remaining_flight = list(in_flight)
        video_mids_to_wait: list[tuple[int, list[str]]] = []
        while remaining_flight:
            if job["_cancel"].is_set():
                job["status"] = "cancelled"
                return
            next_flight: list[tuple[int, int, float]] = []
            for f_idx, seq_val, dl_ts in remaining_flight:
                if time.time() > dl_ts:
                    msg = "Timed out waiting for Google Flow generation result"
                    job["scenes"][f_idx]["status"] = "failed"
                    job["scenes"][f_idx]["error"] = msg
                    failed_indices[f_idx] = msg
                    continue
                try:
                    reply = _collect_standard_result(tab_id, seq_val, video=video, timeout=0.05)
                except TimeoutError:
                    next_flight.append((f_idx, seq_val, dl_ts))
                    continue
                except Exception as exc:
                    msg = str(exc)
                    if auto_fallback and _BLOCK_ERR_RE.search(msg) and not block_reason:
                        block_reason = msg
                        _STANDARD_BLOCKED_UNTIL = time.time() + 900.0
                    job["scenes"][f_idx]["status"] = "failed"
                    job["scenes"][f_idx]["error"] = msg
                    failed_indices[f_idx] = msg
                    continue

                if reply.get("images"):
                    imgs = reply["images"]
                    mids = [str(im["mediaId"]) for im in imgs]
                    job["media_ids"].extend(mids)
                    job["scenes"][f_idx]["status"] = "done"
                    job["scenes"][f_idx]["media_ids"] = mids
                    done_indices.add(f_idx)
                    job["completed"] += 1
                    if want_download:
                        for sub_k, im in enumerate(imgs):
                            suffix = f"_{sub_k + 1}" if len(imgs) > 1 else ""
                            fname = f"{f_idx + 1:03d}_scene{suffix}.jpg"
                            dl_queue.append((f_idx, {"id": str(im["mediaId"]), "url": im.get("url"), "type": "image", "name": fname, "title": im.get("title", "")}))
                else:
                    mids = [str(m) for m in (reply.get("mediaIds") or [])]
                    if video and mids:
                        video_mids_to_wait.append((f_idx, mids))
                    else:
                        job["media_ids"].extend(mids)
                        job["scenes"][f_idx]["status"] = "done"
                        job["scenes"][f_idx]["media_ids"] = mids
                        done_indices.add(f_idx)
                        job["completed"] += 1
                        if want_download:
                            for mid in mids:
                                dl_queue.append((f_idx, {"id": mid, "type": "image", "name": f"{f_idx + 1:03d}_scene.jpg"}))
            remaining_flight = next_flight
            if remaining_flight:
                time.sleep(0.45)

        for v_idx, mids in video_mids_to_wait:
            try:
                vdl = time.time() + 900.0
                while time.time() < vdl:
                    sts = _rpc(tab_id, RPC["VIDEO_STATUS"], [None, None, [[mid] for mid in mids]], "videoStatus") or []
                    done_all = True
                    for srec in sts:
                        st = srec.get("status")
                        if st in (1, 2, 6):
                            done_all = False
                        elif st is not None and st != 3:
                            raise RuntimeError(f"Flow video {srec.get('mediaId')} failed: {srec.get('error') or st}")
                    if done_all:
                        break
                    time.sleep(2.5)
                job["media_ids"].extend(mids)
                job["scenes"][v_idx]["status"] = "done"
                job["scenes"][v_idx]["media_ids"] = mids
                done_indices.add(v_idx)
                job["completed"] += 1
                if want_download:
                    for mid in mids:
                        dl_queue.append((v_idx, {"id": mid, "type": "video", "name": f"{v_idx + 1:03d}_clip.mp4"}))
            except Exception as exc:
                job["scenes"][v_idx]["status"] = "failed"
                job["scenes"][v_idx]["error"] = str(exc)
                failed_indices[v_idx] = str(exc)

        # ---------------- Phase 3: Parallel download + Flow provenance stamp ----------------
        if want_download and dl_queue:
            job["stage"] = f"downloading {len(dl_queue)} files"
            dl_files = _parallel_download_items(
                tab_id,
                [item for _, item in dl_queue],
                download_folder=download_folder,
                concurrency=conc,
            )
            job["files"].extend(dl_files)
            job["files"].sort(key=lambda f: str(f.get("filename", "")))
            try:
                from .enforcement_gates import record_flow_provenance

                ok_dl = [f for f in dl_files if f.get("path") and not f.get("error")]
                if ok_dl:
                    target_dl_dir = Path(ok_dl[0]["path"]).resolve().parent
                    prov_path = record_flow_provenance(
                        target_dl_dir,
                        ok_dl,
                        job_id=job["job_id"],
                        mode="standard",
                        model=model,
                        source_driver="flow_browser_driver",
                    )
                    job["provenance_manifest_path"] = str(prov_path)
            except Exception:
                pass

        # ---------------- Single Clean Bulk Agent Fallback (NO 1-1 fragments!) ----------------
        missing_indices = [i for i in range(len(items)) if i not in done_indices]
        if block_reason and auto_fallback and missing_indices:
            rem_items = [items[i] for i in missing_indices]
            fb_job = _make_job("agent", "agent", len(rem_items), dict(args))
            fb_job["project_id"] = project_id
            job["fallback_job_id"] = fb_job["job_id"]
            job["mode_used"] = "agent_fallback"
            job["stage"] = f"standard blocked ({block_reason[:80]}) -> ONE bulk Agent batch ({len(rem_items)} items)"
            _run_agent_batch_job(fb_job, tab_id, project_id, rem_items, args)
            job["fallback_job"] = _snapshot_job(fb_job)
            job["media_ids"].extend(fb_job.get("media_ids") or [])
            job["files"].extend(fb_job.get("files") or [])
            if fb_job.get("provenance_manifest_path"):
                job["provenance_manifest_path"] = fb_job["provenance_manifest_path"]
            if fb_job["status"] == "done":
                job["status"] = "done"
                job["stage"] = "done (agent bulk fallback)"
                job["completed"] = len(items)
            else:
                job["status"] = "failed"
                job["stage"] = "failed"
                job["error"] = (
                    f"Standard ({block_reason}) + Agent ({fb_job.get('error')}) both failed — "
                    "STOPPED cleanly. NEVER invoke AntiGem image-generator subagent."
                )
        elif failed_indices and not done_indices:
            first_err = next(iter(failed_indices.values()))
            job["status"] = "failed"
            job["stage"] = "failed"
            job["error"] = f"{first_err} — STOPPED cleanly. NEVER invoke AntiGem image-generator subagent."
        elif job["status"] == "running":
            job["status"] = "done"
            job["stage"] = "done"
    except Exception as exc:
        job["status"] = "failed"
        job["stage"] = "failed"
        job["error"] = f"{exc} — STOPPED cleanly. NEVER invoke AntiGem image-generator subagent."
    finally:
        job["_done"].set()


def _text_result(data: Any, is_error: bool = False) -> dict[str, Any]:
    txt = data if isinstance(data, str) else json.dumps(data, indent=2, ensure_ascii=False)
    return {"isError": is_error, "content": [{"type": "text", "text": txt}]}


def call_direct_flow_tool(tool_name: str, args: dict | None = None) -> dict[str, Any]:
    """Execute any ShortVideo bundled flow_* tool natively via Browser Automation MCP (zero extension popups)."""
    raw = dict(args or {})
    try:
        # 1. Status & connection
        if tool_name in ("flow_get_connection_status", "flow_get_tab_status", "flow_check_google_login"):
            tab_id, ui = _ensure_flow_tab(switch_active=False)
            logged_in = not bool(ui.get("signIn"))
            return _text_result({
                "logged_in": logged_in,
                "account": ui.get("account"),
                "project_id": ui.get("projectId"),
                "settings": ui.get("settingsText"),
                "tab_id": tab_id,
                "agent_on": bool(ui.get("agentOn")),
                "engine": "in_repo_browser_mcp",
                "standard_blocked_cooldown": time.time() < _STANDARD_BLOCKED_UNTIL,
            })

        if tool_name == "flow_get_composer_settings":
            tab_id, ui = _ensure_flow_tab(switch_active=False)
            return _text_result(ui.get("settingsText") or "")

        if tool_name == "flow_get_model_and_prompt_guide":
            return _text_result(MODELS_GUIDE_MARKDOWN)

        if tool_name == "flow_get_default_agent_instructions":
            return _text_result({"instructions": DEFAULT_AGENT_INSTRUCTIONS})

        if tool_name == "flow_fetch_live_models":
            tab_id, _ = _ensure_flow_tab(switch_active=False)
            res = _rpc(tab_id, RPC["MODELS"], [], "models")
            return _text_result(res)

        if tool_name == "flow_list_projects":
            tab_id, _ = _ensure_flow_tab(switch_active=False)
            res = _rpc(tab_id, RPC["PROJECTS"], [None, 50], "projects")
            return _text_result(res)

        if tool_name == "flow_create_project":
            tab_id, _ = _ensure_flow_tab(switch_active=True)
            title = raw.get("title") or time.strftime("ShortVideo %b %d %H:%M")
            created = _rpc(tab_id, RPC["CREATE_PROJECT"], ["projects/*", [None, [title]], [None, 22]], "created")
            if created and created.get("projectId"):
                _navigate_project(tab_id, created["projectId"])
            return _text_result(created)

        if tool_name == "flow_rename_project":
            tab_id, ui = _ensure_flow_tab(switch_active=False)
            pid = raw.get("project_id") or ui.get("projectId")
            title = raw.get("new_name") or raw.get("title") or ""
            res = _rpc(tab_id, RPC["RENAME_PROJECT"], [f"projects/{pid}", [title]], "renamed")
            return _text_result(res)

        if tool_name == "flow_open_project":
            tab_id, _ = _ensure_flow_tab(project_id=raw.get("project_id"), switch_active=True)
            return _text_result({"ok": True, "project_id": raw.get("project_id"), "tab_id": tab_id})

        if tool_name == "flow_list_project_media":
            tab_id, ui = _ensure_flow_tab(switch_active=False)
            pid = raw.get("project_id") or ui.get("projectId")
            items = _rpc(tab_id, RPC["PROJECT_CONTENTS"], [f"projects/{pid}"], "contents") or []
            if not raw.get("include_trashed"):
                items = [m for m in items if not m.get("trashed")]
            return _text_result({"project_id": pid, "count": len(items), "media": items})

        if tool_name == "flow_get_latest_project_media":
            tab_id, ui = _ensure_flow_tab(switch_active=False)
            pid = raw.get("project_id") or ui.get("projectId")
            items = [m for m in (_rpc(tab_id, RPC["PROJECT_CONTENTS"], [f"projects/{pid}"], "contents") or []) if not m.get("trashed")]
            n = int(raw.get("count") or 1)
            latest = items[:n] if items else []
            return _text_result(latest[0] if n == 1 and latest else {"media": latest})

        if tool_name == "flow_search_project_assets":
            tab_id, ui = _ensure_flow_tab(switch_active=False)
            pid = raw.get("project_id") or ui.get("projectId")
            q = str(raw.get("query") or "").strip().lower()
            items = [m for m in (_rpc(tab_id, RPC["PROJECT_CONTENTS"], [f"projects/{pid}"], "contents") or []) if not m.get("trashed")]
            exact = [m for m in items if q in str(m.get("title") or "").lower() or q in str(m.get("prompt") or "").lower()]
            return _text_result({"query": raw.get("query"), "exact": exact, "similar": []})

        if tool_name in ("flow_download_single_media", "flow_download_media_files"):
            tab_id, ui = _ensure_flow_tab(switch_active=False)
            folder = raw.get("download_folder") or raw.get("folder")
            mids = raw.get("media_ids") or ([raw["media_id"]] if raw.get("media_id") else [])
            if not mids:
                return _text_result("media_id or media_ids required", is_error=True)
            prefix = raw.get("prefix") or ""
            start_idx = int(raw.get("start_index") or 1)
            items = []
            for k, mid in enumerate(mids):
                name = raw.get("filename") if (len(mids) == 1 and raw.get("filename")) else f"{start_idx + k:03d}_{prefix or 'flow'}_{str(mid)[:8]}"
                items.append({"id": str(mid), "name": name, "type": raw.get("type")})
            files = _parallel_download_items(tab_id, items, download_folder=folder, concurrency=int(raw.get("concurrency") or 8))
            return _text_result({"files": files, "count": len(files)})

        if tool_name == "flow_run_page_javascript":
            tab_id, _ = _ensure_flow_tab(switch_active=False)
            expr = raw.get("expression") or raw.get("code") or raw.get("script") or "true"
            return _text_result(_BM.eval_js(tab_id, expr, timeout=30.0))

        if tool_name == "flow_reload_browser_tab":
            tab_id, _ = _ensure_flow_tab(switch_active=False)
            _BM.eval_js(tab_id, "location.reload(); true;")
            return _text_result({"reloaded": True, "tab_id": tab_id})

        if tool_name == "flow_set_tab_zoom":
            tab_id, _ = _ensure_flow_tab(switch_active=False)
            z = float(raw.get("zoom") or 1.0)
            _BM.eval_js(tab_id, f"document.body.style.zoom = {json.dumps(str(z))}; true;")
            return _text_result({"zoom": z})

        if tool_name == "flow_get_tab_zoom":
            tab_id, _ = _ensure_flow_tab(switch_active=False)
            z = _BM.eval_js(tab_id, "parseFloat(document.body.style.zoom || '1')")
            return _text_result({"zoom": z or 1.0})

        if tool_name == "flow_lock_browser_tab":
            tab_id, _ = _ensure_flow_tab(switch_active=False)
            _BM._locked_tabs.add(tab_id)
            return _text_result({"locked": True, "tab_id": tab_id})

        if tool_name == "flow_diagnose_extension_health":
            tab_id, ui = _ensure_flow_tab(switch_active=False)
            return _text_result({
                "healthy": True,
                "mode": "in_repo_browser_mcp",
                "composer_helper_v": HELPER_VERSION,
                "agent_helper_v": AGENT_VERSION,
                "logged_in": not bool(ui.get("signIn")),
                "project_id": ui.get("projectId"),
            })

        if tool_name in ("flow_get_ui_diagnostics", "flow_highlight_controls"):
            tab_id, _ = _ensure_flow_tab(switch_active=(tool_name == "flow_highlight_controls"))
            diag = _js(tab_id, "({ ui: s.ui(), diagnostics: s.uiDiagnostics ? s.uiDiagnostics() : null, viewport: s.viewportProfile ? s.viewportProfile() : null, quota: s.detectQuotaNotice ? s.detectQuotaNotice() : null, submit: s.submitInfo() })")
            ag = _agent_js(tab_id, f"a.highlightControls({int(raw.get('duration_ms') or 3000)})") if (tool_name == "flow_highlight_controls" or raw.get("highlight")) else _agent_js(tab_id, "a.status()")
            return _text_result({"mode": "in_repo_browser_mcp", "tab_id": tab_id, **(diag if isinstance(diag, dict) else {}), "agent": ag})

        if tool_name in ("flow_get_model_status", "flow_report_quota_and_fallback"):
            cur = str(raw.get("model") or "").strip() or None
            nxt = next_fallback_image_model(cur) if cur else "Nano Banana 2.1"
            return _text_result({
                "default_image_model": "Nano Banana 2.1",
                "default_video_model": "Omni Flash 1.2",
                "image_models": list(IMAGE_KEYS.keys()),
                "video_models": ["Omni Flash 1.2", "Veo 3.1 - Lite"],
                "image_aspect_ratios": ["8:1", "4:1", "21:9", "16:9", "3:2", "4:3", "5:4", "1:8", "1:4", "9:16", "2:3", "3:4", "4:5", "1:1"],
                "image_resolutions": ["1k", "2k"],
                "thinking_levels": ["Low", "Medium", "High"],
                "quota_fallback_chain": IMAGE_QUOTA_CHAIN,
                "recommended_next_model": nxt,
            })

        if tool_name == "flow_open_character_studio":
            tab_id, ui = _ensure_flow_tab(project_id=raw.get("project_id"), switch_active=True)
            pid = ui.get("projectId") or _BM._last_project_id
            if pid:
                _BM.eval_js(tab_id, f"location.href = 'https://labs.google/fx/tools/flow/project/{pid}/character'; true;")
            return _text_result({"success": True, "project_id": pid, "entry_method": "direct_route"})

        # Agent mode controls
        if tool_name == "flow_get_agent_mode_status":
            tab_id, _ = _ensure_flow_tab(switch_active=False)
            return _text_result(_agent_js(tab_id, "a.status()"))

        if tool_name == "flow_set_agent_mode_enabled":
            tab_id, _ = _ensure_flow_tab(switch_active=True)
            active = bool(raw.get("active", True))
            return _text_result(_agent_js(tab_id, f"a.setAgent({json.dumps(active)})"))

        if tool_name == "flow_configure_agent_mode_settings":
            tab_id, _ = _ensure_flow_tab(switch_active=True)
            cfg = {
                "confirm": raw.get("confirm", "Never"),
                "imageModel": raw.get("image_model"),
                "aspect": raw.get("aspect_ratio"),
                "imageCount": raw.get("count"),
            }
            return _text_result(_agent_js(tab_id, f"a.configure({json.dumps(cfg)})"))

        if tool_name == "flow_set_agent_custom_instructions":
            tab_id, _ = _ensure_flow_tab(switch_active=True)
            txt = str(raw.get("instructions") or raw.get("custom_instructions") or DEFAULT_AGENT_INSTRUCTIONS)
            return _text_result(_agent_js(tab_id, f"a.syncInstructions({json.dumps(txt)})"))

        if tool_name == "flow_approve_agent_credit_prompts":
            tab_id, _ = _ensure_flow_tab(switch_active=False)
            return _text_result(_agent_js(tab_id, "a.approve()"))

        if tool_name == "flow_open_agent_chat_panel":
            tab_id, _ = _ensure_flow_tab(switch_active=True)
            return _text_result(_agent_js(tab_id, "a.openFullChat()"))

        if tool_name in ("flow_break_script_into_storyboard", "flow_detect_script_characters"):
            script_txt = str(raw.get("script_text") or raw.get("script") or "")
            blocks = [b.strip() for b in re.split(r"\n\s*\n+", script_txt) if b.strip()]
            return _text_result({"scenes": [{"index": i + 1, "prompt": b} for i, b in enumerate(blocks)], "count": len(blocks)})

        if tool_name in ("flow_upload_local_media", "flow_upload_character_reference"):
            tab_id, ui = _ensure_flow_tab(project_id=raw.get("project_id"), switch_active=True)
            pid = ui.get("projectId") or _BM._last_project_id
            paths = raw.get("file_paths") or ([raw["file_path"]] if raw.get("file_path") else [])
            ids = [_resolve_reference(tab_id, str(pid), str(p)) for p in paths]
            return _text_result({"media_ids": ids})

        if tool_name == "flow_attach_prompt_references":
            tab_id, ui = _ensure_flow_tab(project_id=raw.get("project_id"), switch_active=True)
            pid = str(ui.get("projectId") or _BM._last_project_id or "")
            refs = raw.get("references") or raw.get("media_ids") or []
            lib = _rpc(tab_id, RPC["PROJECT_CONTENTS"], [f"projects/{pid}"], "contents") or []
            names = {str(m["mediaId"]): (m.get("title") or str(m["mediaId"])) for m in lib}
            attached = []
            with _BM.tab_lock(tab_id):
                for r in refs:
                    rid = _resolve_reference(tab_id, pid, str(r))
                    _attach_reference(tab_id, rid, names.get(rid, rid))
                    attached.append(rid)
            return _text_result({"attached": attached})

        if tool_name in ("flow_rename_project_media", "flow_rename_character_reference"):
            tab_id, _ = _ensure_flow_tab(switch_active=False)
            mid = raw.get("media_id")
            if not mid:
                return _text_result("media_id is required", is_error=True)
            rec = _rpc(tab_id, RPC["GET_MEDIA"], [mid], "media") or {}
            wf_id = rec.get("workflowId") or mid
            new_title = str(raw.get("new_name") or raw.get("title") or raw.get("name") or "")
            res = _rpc(tab_id, RPC["RENAME_WORKFLOW"], [wf_id, new_title], "ok")
            return _text_result({"renamed": True, "workflow_id": wf_id, "title": new_title, "result": res})

        if tool_name in ("flow_trash_project_media", "flow_restore_trashed_media"):
            tab_id, _ = _ensure_flow_tab(switch_active=False)
            mids = raw.get("media_ids") or ([raw["media_id"]] if raw.get("media_id") else [])
            trash = (tool_name == "flow_trash_project_media")
            wf_ids = []
            for mid in mids:
                rec = _rpc(tab_id, RPC["GET_MEDIA"], [mid], "media") or {}
                wf_ids.append(rec.get("workflowId") or mid)
            res = _rpc(tab_id, RPC["UPDATE_WORKFLOWS"], [wf_ids, None, None, trash], "ok")
            return _text_result({"trashed": trash, "workflow_ids": wf_ids, "result": res})

        if tool_name == "flow_list_saved_characters":
            tab_id, ui = _ensure_flow_tab(switch_active=False)
            pid = raw.get("project_id") or ui.get("projectId")
            items = [m for m in (_rpc(tab_id, RPC["PROJECT_CONTENTS"], [f"projects/{pid}"], "contents") or []) if not m.get("trashed")]
            return _text_result({"project_id": pid, "characters": items})

        if tool_name == "flow_check_video_render_status":
            tab_id, _ = _ensure_flow_tab(switch_active=False)
            mids = raw.get("media_ids") or ([raw["media_id"]] if raw.get("media_id") else [])
            sts = _rpc(tab_id, RPC["VIDEO_STATUS"], [None, None, [[m] for m in mids]], "videoStatus") or []
            return _text_result({"statuses": sts})

        if tool_name in ("flow_generate_character_reference", "flow_run_character_asset_pipeline"):
            char_prompt = raw.get("prompt") or raw.get("description") or ""
            if not char_prompt and raw.get("name"):
                char_prompt = f"Clean 2D flat cartoon comic character reference sheet on plain cream backdrop: {raw['name']}"
            if not char_prompt:
                return _text_result("prompt or description required for character reference", is_error=True)
            merged = dict(raw)
            merged["prompt"] = char_prompt
            merged.setdefault("generation_mode", "standard")
            merged.setdefault("image_model", "Nano Banana 2.1")
            merged.setdefault("aspect_ratio", "3:4")
            return call_direct_flow_tool("flow_generate_media_smart", merged)

        if tool_name in ("flow_edit_existing_image", "flow_edit_existing_video", "flow_extend_omni_video", "flow_chain_next_video_scene"):
            mid = raw.get("media_id") or raw.get("reference_media_id")
            pr = raw.get("prompt") or ""
            if not mid or not pr:
                return _text_result("media_id and prompt are required", is_error=True)
            merged = dict(raw)
            merged["prompt"] = pr
            merged["references"] = [mid, *(raw.get("references") or [])]
            merged.setdefault("generation_mode", "standard")
            merged["media_type"] = "video" if "video" in tool_name else "image"
            return call_direct_flow_tool("flow_generate_media_smart", merged)

        if tool_name == "flow_get_job_status":
            wait_s = max(0.0, min(50.0, float(raw.get("wait_seconds") or 0)))
            jid = raw.get("job_id")
            if jid:
                with _JOBS_LOCK:
                    job = _JOBS.get(str(jid))
                if not job:
                    return _text_result(f"Unknown Flow job id: {jid}", is_error=True)
                if wait_s > 0:
                    job["_done"].wait(timeout=wait_s)
                return _text_result(_snapshot_job(job))
            jids = raw.get("job_ids") or []
            if jids:
                out = []
                for one_id in jids:
                    with _JOBS_LOCK:
                        jb = _JOBS.get(str(one_id))
                    if jb and wait_s > 0:
                        jb["_done"].wait(timeout=min(wait_s, 10.0))
                    if jb:
                        out.append(_snapshot_job(jb))
                return _text_result({"jobs": out})
            with _JOBS_LOCK:
                return _text_result({"jobs": [_snapshot_job(j) for j in _JOBS.values()]})

        if tool_name == "flow_cancel_generation_job":
            jid = str(raw.get("job_id") or raw.get("batch_id") or "")
            with _JOBS_LOCK:
                job = _JOBS.get(jid)
            if not job:
                return _text_result(f"Unknown Flow job id: {jid}", is_error=True)
            job["_cancel"].set()
            return _text_result({"cancelled": True, "job_id": jid})

        if tool_name in ("flow_upscale_image", "flow_upscale_latest_media"):
            tab_id, ui = _ensure_flow_tab(switch_active=True)
            pid = ui.get("projectId")
            mid = raw.get("media_id")
            if not mid:
                items = [m for m in (_rpc(tab_id, RPC["PROJECT_CONTENTS"], [f"projects/{pid}"], "contents") or []) if m.get("type") == "image" and not m.get("trashed")]
                if not items:
                    return _text_result("No image found to upscale", is_error=True)
                mid = items[0]["mediaId"]
            rec = _rpc(tab_id, RPC["GET_MEDIA"], [mid], "media") or {}
            title = rec.get("title") or mid
            with _BM.tab_lock(tab_id):
                exp = {"rpcs": [RPC["UPSCALE_IMAGE"]], "mediaId": mid, "dryRun": bool(raw.get("dry_run", False))}
                mark = (_js(tab_id, f"(s.expect({json.dumps(json.dumps(exp))}), s.capMark())") or {}).get("n", 0)
                _js(tab_id, f"s.gridSearch({json.dumps(title)})")
                time.sleep(0.5)
                _js(tab_id, f"s.tileMenu({json.dumps(title)})")
                time.sleep(0.3)
                _js(tab_id, "s.menuClick('Download')")
                time.sleep(0.25)
                res_lbl = str(raw.get("resolution") or "2K") + " Upscaled"
                _js(tab_id, f"s.menuClick({json.dumps(res_lbl)})")
                dl = time.time() + 15.0
                seq = None
                while time.time() < dl:
                    s = _js(tab_id, f"s.capSent({mark})")
                    if isinstance(s, dict) and s.get("found"):
                        seq = s.get("seq")
                        break
                    time.sleep(0.2)
                _js(tab_id, "s.clearExpect()")
            if seq is None:
                return _text_result("Failed triggering upscale", is_error=True)
            rep = _collect_standard_result(tab_id, int(seq), video=False)
            return _text_result(rep)

        # Primary smart generation tool & standard/agent variants
        if tool_name in (
            "flow_generate_media_smart",
            "flow_generate_images_standard",
            "flow_generate_videos_standard",
            "flow_batch_generate_standard",
            "flow_run_agent_mode_storyboard",
            "flow_run_agent_mode_bulk_queue",
            "flow_run_storyboard_pipeline",
        ):
            gen_mode = str(raw.get("generation_mode") or "standard").strip().lower()
            if tool_name in ("flow_run_agent_mode_storyboard", "flow_run_agent_mode_bulk_queue"):
                gen_mode = "agent"
            elif gen_mode not in ("agent", "standard"):
                gen_mode = "standard"

            if time.time() < _STANDARD_BLOCKED_UNTIL and gen_mode == "standard" and bool(raw.get("auto_fallback", True)):
                gen_mode = "agent"

            prompts = raw.get("prompts") or []
            items = raw.get("items") or []
            if not items:
                if prompts:
                    ref_map = raw.get("prompt_ref_map") or []
                    for i, pr in enumerate(prompts):
                        if isinstance(pr, dict):
                            items.append(dict(pr))
                        else:
                            refs = ref_map[i] if i < len(ref_map) else (raw.get("references") or [])
                            items.append({"prompt": str(pr), "references": list(refs)})
                elif raw.get("prompt"):
                    items.append({
                        "prompt": str(raw["prompt"]),
                        "references": list(raw.get("references") or []),
                        "start_frame": raw.get("start_frame"),
                        "end_frame": raw.get("end_frame"),
                    })
                elif raw.get("script_text"):
                    blocks = [b.strip() for b in re.split(r"\n\s*\n+", str(raw["script_text"])) if b.strip()]
                    items = [{"prompt": b, "references": list(raw.get("references") or [])} for b in blocks]

            if not items:
                return _text_result("prompts, items, prompt, or script_text is required", is_error=True)

            tab_id, ui = _ensure_flow_tab(
                project_id=raw.get("project_id"),
                new_project=bool(raw.get("new_project", False)),
                title=raw.get("title"),
                switch_active=True,
            )
            if ui.get("signIn") and not ui.get("ready"):
                return _text_result({
                    "status": "LOGIN_REQUIRED",
                    "message": "Please sign in to Google in the Flow tab in the AntiGem browser, then say continue.",
                })
            pid = str(ui.get("projectId") or raw.get("project_id") or "")
            is_video = (
                tool_name == "flow_generate_videos_standard"
                or str(raw.get("media_type") or "image").lower() == "video"
            )
            run_args = dict(raw)
            if is_video:
                run_args["media_type"] = "video"

            job = _make_job("batch", gen_mode, len(items), run_args)
            job["project_id"] = pid

            target_fn = _run_agent_batch_job if gen_mode == "agent" else _run_standard_batch_job
            t = threading.Thread(target=target_fn, args=(job, tab_id, pid, items, run_args), daemon=True)
            t.start()

            wait_s = max(0.0, min(45.0, float(raw.get("wait_seconds") if raw.get("wait_seconds") is not None else 20.0)))
            if wait_s > 0:
                job["_done"].wait(timeout=wait_s)
            return _text_result(_snapshot_job(job))

        return _text_result(
            f"Tool '{tool_name}' is not implemented in local browser driver yet; open Flow tab and use standard/agent workflow.",
            is_error=True,
        )
    except Exception as exc:
        return _text_result(f"In-repo Flow driver error ({tool_name}): {exc}", is_error=True)
