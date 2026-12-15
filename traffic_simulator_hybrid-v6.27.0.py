# -*- coding: utf-8 -*-
"""
Traffic Simulator Hybrid Bot — urllib + Playwright Dual Engine
Version: 3.2.0-hybrid-hardened
Features:
  - Synchronized Device Fingerprint Emulation (Viewport, Screen, DPR, Navigator, WebGL1/2)
  - 3 Security Tiers: Light (Fast), Medium (Balanced), High (Full Stealth + WebGL1/2)
  - Clean Main Menu + [P] Profiles Manager (Create, Run, Edit, Delete) + [S] Settings
  - Thread-Safe Parallel Workers (1=Safe/Termux, 2+=Fast/PC) with Worker Tags
  - Single-Line In-Place Live Status Ticker + Alternating Transparent/Shaded Cards
  - Custom Multi-Step Funnel Mode (2, 3, 4+ steps, Link-or-Popup Auto Click, Random Match + Stale DOM Guard)
  - Custom Final Link Visit/Dwell Time with Safe Scroll & Mouse Movement
  - Android Termux Native Chromium Auto-Detection & Low-RAM Optimization
  - Single-Message Live Telegram Progress Dashboard (editMessageText)
"""
import base64
import ast
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import datetime
import html
import hashlib
from html.parser import HTMLParser
import http.client
import json
import os
import random
import re
import select
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import atexit
import signal
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field, asdict
import platform
from typing import Any, Dict, List, Optional, Tuple

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


def _configure_windows_console():
    if os.name != "nt":
        return
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        h_out = kernel32.GetStdHandle(-11)
        out_mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(h_out, ctypes.byref(out_mode)):
            kernel32.SetConsoleMode(h_out, out_mode.value | 0x0004)
        # Disable QuickEdit Mode (0x0040) so clicking inside the terminal never freezes Python!
        h_in = kernel32.GetStdHandle(-10)
        in_mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(h_in, ctypes.byref(in_mode)):
            new_in = (in_mode.value & ~0x0040) | 0x0080
            kernel32.SetConsoleMode(h_in, new_in)
    except Exception:
        os.system("")


_configure_windows_console()

try:
    from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False

def _resolve_stealth_callable():
    try:
        import playwright_stealth as _ps
        if hasattr(_ps, "stealth_sync") and callable(getattr(_ps, "stealth_sync")):
            return getattr(_ps, "stealth_sync")
        if hasattr(_ps, "Stealth"):
            _st_cls = getattr(_ps, "Stealth")
            try:
                _inst = _st_cls()
                if hasattr(_inst, "apply_stealth_sync") and callable(getattr(_inst, "apply_stealth_sync")):
                    return getattr(_inst, "apply_stealth_sync")
            except Exception:
                pass
            def _apply_ps_class(pg):
                try:
                    _st_cls().apply_stealth_sync(pg)
                except TypeError:
                    _st_cls(pg)
            return _apply_ps_class
    except Exception:
        pass
    return None

stealth_sync = _resolve_stealth_callable()
STEALTH_AVAILABLE = callable(stealth_sync)

try:
    from curl_cffi import requests as curl_requests
    CURL_CFFI_AVAILABLE = True
except ImportError:
    CURL_CFFI_AVAILABLE = False


class C:
    RESET = "\033[0m"; BOLD = "\033[1m"; DIM = "\033[2m"
    RED = "\033[91m"; GREEN = "\033[92m"; YELLOW = "\033[93m"
    BLUE = "\033[94m"; MAGENTA = "\033[95m"; CYAN = "\033[96m"; WHITE = "\033[97m"
    SHADE_BG = "\033[48;5;235m"


APP_COLORS = {
    "Facebook": "\033[38;5;33m" + C.BOLD,
    "Messenger": "\033[38;5;99m" + C.BOLD,
    "Instagram": "\033[38;5;205m" + C.BOLD,
    "TikTok": "\033[38;5;51m" + C.BOLD,
    "X": "\033[38;5;255m" + C.BOLD,
    "Chrome": "\033[38;5;40m" + C.BOLD,
    "Safari": "\033[38;5;39m" + C.BOLD,
}
GEO_COLOR = "\033[38;5;110m"

_UI_LOCK = threading.Lock()
_STATS_LOCK = threading.Lock()
_LIVE_STATUS_TEXT = ""
_LIVE_STATUS_LOCK = threading.Lock()


_LAST_TG_STEP_PUSH_TS = 0.0
_LAST_TG_STEP_TXT = ""


def set_live_status(text):
    global _LIVE_STATUS_TEXT, _LAST_TG_STEP_PUSH_TS, _LAST_TG_STEP_TXT
    clean_t = str(text or "").strip()
    with _LIVE_STATUS_LOCK:
        _LIVE_STATUS_TEXT = clean_t
    if not clean_t or "_REMOTE_CTRL" not in globals():
        return
    now = time.perf_counter()
    if clean_t != _LAST_TG_STEP_TXT and (now - _LAST_TG_STEP_PUSH_TS) >= 1.6:
        _LAST_TG_STEP_TXT = clean_t
        _LAST_TG_STEP_PUSH_TS = now
        try:
            with _REMOTE_CTRL._lock:
                if _REMOTE_CTRL._runtime_snapshot.get("active"):
                    _REMOTE_CTRL._runtime_snapshot["step_detail"] = clean_t
                    cur_scr = _REMOTE_CTRL._screen
            if cur_scr == "running" and _REMOTE_CTRL.enabled:
                threading.Thread(target=_REMOTE_CTRL.render_screen, daemon=True).start()
        except Exception:
            pass


def get_live_status():
    with _LIVE_STATUS_LOCK:
        return _LIVE_STATUS_TEXT


def _safe_int(val, default, min_v=None, max_v=None):
    try:
        n = int(str(val).strip())
    except Exception:
        n = int(default)
    if min_v is not None:
        n = max(min_v, n)
    if max_v is not None:
        n = min(max_v, n)
    return n


def format_app(app_name, suffix=""):
    if app_name == "TikTok":
        return f"\033[38;5;51m{C.BOLD}Tik\033[38;5;197m{C.BOLD}Tok{suffix}{C.RESET}"
    if app_name == "X":
        return f"{C.WHITE}{C.BOLD}X (Twitter){suffix}{C.RESET}"
    color = APP_COLORS.get(app_name, C.WHITE + C.BOLD)
    return f"{color}{app_name}{suffix}{C.RESET}"


def _display_color(headless):
    return f"{C.CYAN}{C.BOLD}" if headless else f"{C.GREEN}{C.BOLD}"


def _security_color(sec_level):
    sec = str(sec_level or "medium").lower()
    if sec == "high":
        return f"{C.RED}{C.BOLD}"
    if sec == "light":
        return f"{C.GREEN}{C.BOLD}"
    return f"{C.YELLOW}{C.BOLD}"


def _engine_badge(engine, headless=True, sec_level="medium"):
    if engine == "playwright":
        mode_s = "HEADLESS" if headless else "VISIBLE"
        sec_s = str(sec_level or "medium").upper()
        d_col = _display_color(bool(headless))
        s_col = _security_color(sec_level)
        return f"{C.MAGENTA}{C.BOLD}[PW:{C.RESET} {d_col}{mode_s}{C.RESET} {C.WHITE}{C.BOLD}|{C.RESET} {s_col}{sec_s}{C.RESET}{C.MAGENTA}{C.BOLD}]{C.RESET}"
    tls_s = "TLS/JA3" if CURL_CFFI_AVAILABLE else "URLLIB"
    return f"{C.GREEN}{C.BOLD}[HTTP: {tls_s}]{C.RESET}"


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
VERSION_CACHE_FILE = os.path.join(BASE_DIR, "versions_cache.json")
SCRIPT_VERSION = "6.27.0"
TELEGRAM_CONFIG_FILE = os.path.join(BASE_DIR, "telegram_config.json")
LAST_CONFIG_FILE = os.path.join(BASE_DIR, "last_config.json")
RESUME_STATE_FILE = os.path.join(BASE_DIR, "resume_state.json")
SETTINGS_FILE = os.path.join(BASE_DIR, "bot_settings.json")
PROFILES_FILE = os.path.join(BASE_DIR, "profiles.json")
PROXIES_DIR = os.path.join(BASE_DIR, "proxies")

DEFAULT_CLICKS = 10
DEFAULT_DELAY = "1-10"
DEFAULT_FINAL_DWELL = "5-12"
BACK_TOKEN = "__GO_BACK__"

SMARTLINK_DOMAINS = {
    "auctionr.org", "adf.ly", "shorte.st", "linkvertise.com", "linkvertise.net",
    "ouo.io", "ouo.press", "bc.vc", "shrink.me", "shrinkearn.com", "clk.sh",
    "exe.io", "exey.io", "dropgalaxy.com", "cpmlink.net", "za.gl", "gplinks.in",
    "mdisk.me", "yoshare.net", "cuty.io", "tii.ai", "sub2unlock.com",
    "sub2unlock.net", "boost.ink", "boosts.ink", "srt.am", "v.gd", "is.gd",
    "tinyurl.com", "bit.ly", "cutt.ly", "rebrand.ly", "t.ly",
}


def _is_termux_env():
    return "com.termux" in os.environ.get("PREFIX", "") or os.path.isdir("/data/data/com.termux")


def term_width():
    try:
        cols = shutil.get_terminal_size((88, 24)).columns - 1
        cap = 64 if _is_termux_env() else 96
        return max(36, min(cap, cols))
    except Exception:
        return 54 if _is_termux_env() else 84


def is_mobile_screen():
    return term_width() < 54


def reveal_lines(lines, delay=0.025):
    with _UI_LOCK:
        for idx, line in enumerate(lines):
            print(line, flush=True)
            if delay > 0 and idx < len(lines) - 1:
                time.sleep(delay)


def print_section(title, color=C.CYAN):
    w = term_width()
    reveal_lines([
        f"\n{color}{C.BOLD}" + "=" * w,
        f"  {title[:w - 4]}",
        "=" * w + f"{C.RESET}",
    ], delay=0.015)


def short_url(url, max_len=None):
    if max_len is None:
        max_len = max(22, term_width() - 16)
    s = str(url or "")
    return s if len(s) <= max_len else s[: max_len - 3] + "..."


def _fmt_time(sec):
    if sec < 60:
        return f"{sec:4.1f}s"
    total_s = int(round(sec))
    h, rem = divmod(total_s, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h}h {m:02d}m {s:02d}s"
    return f"{m:02d}m {s:02d}s"


def _check_user_stop(stop_event=None):
    if "_REMOTE_CTRL" in globals() and _REMOTE_CTRL.is_force_stopped():
        if stop_event is not None:
            stop_event.set()
        return True
    if stop_event is not None and stop_event.is_set():
        return True
    try:
        if os.name == "nt":
            import msvcrt
            while msvcrt.kbhit():
                ch = msvcrt.getwch()
                if ch.lower() in ("q", "x"):
                    if stop_event is not None:
                        stop_event.set()
                    return True
    except Exception:
        pass
    return False


def wait_with_progress(seconds, label="Waiting", stop_event=None, on_tick=None):
    if seconds <= 0:
        return False
    spinner = ["|", "/", "-", "\\"]
    start = time.perf_counter()
    end = start + seconds
    idx = 0
    w = term_width()
    bar_len = 8 if w < 52 else 14
    max_lbl = max(8, w - bar_len - 24)
    short_lbl = label if len(label) <= max_lbl else label[:max_lbl - 3] + "..."
    last_tick = start

    while True:
        if _check_user_stop(stop_event):
            with _UI_LOCK:
                sys.stdout.write(f"\r  {C.YELLOW}[STOP] {short_lbl} paused.{C.RESET}\033[K\n")
                sys.stdout.flush()
            return True
        now = time.perf_counter()
        if now >= end:
            break
        remaining = end - now
        elapsed = now - start
        pct = min(100.0, (elapsed / seconds) * 100.0)
        filled = int((pct / 100.0) * bar_len)
        bar = ("#" * filled) + ("-" * (bar_len - filled))
        spin = spinner[idx % len(spinner)]
        line = f"  {C.YELLOW}{spin} {short_lbl}: [{C.CYAN}{bar}{C.YELLOW}] {pct:4.0f}% ({_fmt_time(remaining).strip()}){C.RESET}"
        with _UI_LOCK:
            sys.stdout.write("\r" + line + "\033[K")
            sys.stdout.flush()

        if on_tick and (now - last_tick) >= 4.0:
            last_tick = now
            try:
                on_tick(remaining, pct)
            except Exception:
                pass

        idx += 1
        time.sleep(min(0.1, max(0.01, end - time.perf_counter())))

    done_msg = f"  {C.GREEN}[OK] {short_lbl} ({_fmt_time(seconds).strip()}){C.RESET}"
    with _UI_LOCK:
        sys.stdout.write("\r" + done_msg + "\033[K\n")
        sys.stdout.flush()
    return False


def status_step(initial_label, fn, *args, **kwargs):
    """Single-line in-place live Status ticker that cleanly clears once the step completes."""
    set_live_status(initial_label)
    spins = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
    done_ev = threading.Event()
    start_ts = time.perf_counter()

    def _animate():
        idx = 0
        while not done_ev.is_set():
            w = term_width()
            max_txt = max(14, w - 18)
            cur_txt = get_live_status() or initial_label
            if len(cur_txt) > max_txt:
                cur_txt = cur_txt[:max_txt - 3] + "..."
            el = time.perf_counter() - start_ts
            sp = spins[idx % len(spins)]
            line = f"  {C.CYAN}{sp} Status:{C.RESET} {C.WHITE}{cur_txt}{C.RESET} {C.DIM}({el:.1f}s){C.RESET}"
            with _UI_LOCK:
                sys.stdout.write("\r" + line + "\033[K")
                sys.stdout.flush()
            idx += 1
            done_ev.wait(0.15)

    anim_thread = threading.Thread(target=_animate, daemon=True)
    anim_thread.start()
    try:
        res = fn(*args, **kwargs)
    finally:
        done_ev.set()
        anim_thread.join(timeout=0.4)
        with _UI_LOCK:
            sys.stdout.write("\r\033[K")
            sys.stdout.flush()
        set_live_status("")
    return res


def _strip_ansi(s):
    return re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", str(s or ""))


def _wrap_card_line(ln, max_vis):
    vis = _strip_ansi(ln)
    if len(vis) <= max_vis:
        return [ln]
    ansi_prefix = "".join(re.findall(r"\x1b\[[0-9;]*[A-Za-z]", ln))
    out = []
    cur = ""
    cur_len = 0
    i = 0
    n = len(ln)
    while i < n:
        if ln[i] == "\x1b":
            m = re.match(r"\x1b\[[0-9;]*[A-Za-z]", ln[i:])
            if m:
                cur += m.group(0)
                i += len(m.group(0))
                continue
        cur += ln[i]
        cur_len += 1
        if cur_len >= max_vis:
            out.append(cur + C.RESET)
            cur = ansi_prefix + "      "
            cur_len = 6
        i += 1
    if cur and _strip_ansi(cur).strip():
        out.append(cur)
    return out if out else [ln]


def render_session_card(lines, shaded=False):
    """Alternating Transparent vs Frosted/Shaded session result cards with clean PC wrapping."""
    w = term_width()
    inner_max = max(28, w - 6)
    expanded = []
    for ln in lines:
        expanded.extend(_wrap_card_line(ln, inner_max))

    with _UI_LOCK:
        if shaded:
            bar = f"{C.MAGENTA}{C.BOLD}▎{C.RESET}{C.SHADE_BG}"
            print(f"{C.SHADE_BG}{C.MAGENTA}┌" + "─" * (w - 2) + f"┐{C.RESET}", flush=True)
            for ln in expanded:
                print(f"{C.SHADE_BG}{bar} {ln}{C.SHADE_BG}\033[K{C.RESET}", flush=True)
            print(f"{C.SHADE_BG}{C.MAGENTA}└" + "─" * (w - 2) + f"┘{C.RESET}", flush=True)
        else:
            print(f"{C.DIM}" + "─" * w + f"{C.RESET}", flush=True)
            for ln in expanded:
                print(f"  {C.CYAN}┃{C.RESET} {ln}", flush=True)


# ==============================================================================
# PERSISTENT SETTINGS & SAVED PROFILES MANAGER (SCHEMA-VALIDATED)
# ==============================================================================
VALID_TRAFFIC_SOURCES = ("auto", "Facebook", "Instagram", "TikTok", "Messenger", "X", "Chrome", "Safari")

SOCIAL_NUMBER_MAP = {
    "2": "Facebook",
    "3": "Instagram",
    "4": "TikTok",
    "5": "Messenger",
    "6": "X",
    "7": "Chrome",
    "8": "Safari",
}

BASE_APP_WEIGHTS = {
    "Facebook": 38,
    "Instagram": 27,
    "TikTok": 14,
    "X": 9,
    "Messenger": 7,
    "Chrome": 3,
    "Safari": 2,
}


def _parse_single_app_token(tok):
    t = str(tok or "").strip()
    if not t:
        return ""
    if t in SOCIAL_NUMBER_MAP:
        return SOCIAL_NUMBER_MAP[t]
    low = t.lower()
    mapping = {
        "fb": "Facebook", "facebook": "Facebook",
        "ig": "Instagram", "instagram": "Instagram",
        "tt": "TikTok", "tiktok": "TikTok",
        "msg": "Messenger", "messenger": "Messenger",
        "x": "X", "twitter": "X", "x (twitter)": "X",
        "chrome": "Chrome", "safari": "Safari",
    }
    if low in mapping:
        return mapping[low]
    for v in VALID_TRAFFIC_SOURCES:
        if v != "auto" and v.lower() == low:
            return v
    return ""


def _normalize_source_choice(raw_src):
    """
    Returns either "auto" OR a deduplicated list of selected apps (e.g. ["Facebook", "TikTok"]).
    Supports comma/space-separated numbers or names like "2,3", "fb, ig, x", or a list.
    """
    if raw_src is None:
        return "auto"
    if isinstance(raw_src, list):
        tokens = [str(x).strip() for x in raw_src if str(x).strip()]
    else:
        s = str(raw_src).strip()
        if not s or s.lower() in ("1", "auto", "all", "priority"):
            return "auto"
        tokens = [x.strip() for x in re.split(r"[,;/+|\s]+", s) if x.strip()]

    if not tokens or any(t.lower() in ("1", "auto", "all", "priority") for t in tokens):
        return "auto"

    selected = []
    for tok in tokens:
        app_name = _parse_single_app_token(tok)
        if app_name and app_name not in selected:
            selected.append(app_name)

    return selected if selected else "auto"


def format_source_choice(src_val):
    norm = _normalize_source_choice(src_val)
    if norm == "auto":
        return "AUTO (Priority Mix: FB, IG, TT, MSG, X)"
    return "CUSTOM (" + " + ".join(norm) + ")"


def short_source_badge(src_val):
    norm = _normalize_source_choice(src_val)
    if norm == "auto":
        return "AUTO"
    if len(norm) == 1:
        return norm[0]
    return "+".join(norm)


def default_settings():
    is_t = _is_termux_env()
    return {
        "engine": "urllib" if is_t else ("playwright" if PLAYWRIGHT_AVAILABLE else "urllib"),
        "pw_headless": True,
        "security_level": "medium",
        "workers": 1,
        "traffic_source": "auto",
        "is_termux": is_t,
    }


def _normalize_settings(raw):
    base = default_settings()
    if not isinstance(raw, dict):
        return base
    eng = str(raw.get("engine", base["engine"])).lower()
    base["engine"] = eng if eng in ("playwright", "urllib") else base["engine"]
    base["pw_headless"] = bool(raw.get("pw_headless", False if _is_termux_env() else True))
    sec = str(raw.get("security_level", "medium")).lower()
    base["security_level"] = sec if sec in ("light", "medium", "high") else "medium"
    max_w = 2
    base["workers"] = _safe_int(raw.get("workers", 1), 1, min_v=1, max_v=max_w)
    base["traffic_source"] = _normalize_source_choice(raw.get("traffic_source", "auto"))
    return base


def load_settings():
    if os.path.isfile(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                return _normalize_settings(json.load(f))
        except Exception:
            pass
    return default_settings()


def save_settings(st):
    try:
        clean = _normalize_settings(st)
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(clean, f, indent=2)
    except Exception:
        pass


def _normalize_profile_cfg(cfg):
    st = load_settings()
    d = dict(cfg) if isinstance(cfg, dict) else {}
    urls = d.get("urls")
    if not isinstance(urls, list) or not urls:
        urls = ["https://example.com"]
    d["urls"] = [str(u).strip() for u in urls if str(u).strip()]
    funnel = d.get("funnel_urls")
    if isinstance(funnel, list) and len(funnel) >= 2:
        d["funnel_urls"] = [str(x).strip() for x in funnel if str(x).strip()]
    else:
        d["funnel_urls"] = None
    d["total"] = _safe_int(d.get("total", DEFAULT_CLICKS), DEFAULT_CLICKS, min_v=1)
    d["raw_delay"] = str(d.get("raw_delay", DEFAULT_DELAY))
    d["funnel_gap"] = str(d.get("funnel_gap", "2-5"))
    d["final_dwell"] = str(d.get("final_dwell", DEFAULT_FINAL_DWELL))
    d["raw_proxy"] = str(d.get("raw_proxy") or "none")
    d["raw_ref"] = str(d.get("raw_ref") or "auto")
    eng = str(d.get("engine", st["engine"])).lower()
    d["engine"] = eng if eng in ("playwright", "urllib") else st["engine"]
    d["pw_headless"] = bool(d.get("pw_headless", st["pw_headless"]))
    sec = str(d.get("security_level", st["security_level"])).lower()
    d["security_level"] = sec if sec in ("light", "medium", "high") else st["security_level"]
    max_w = 2
    d["workers"] = _safe_int(d.get("workers", st["workers"]), st["workers"], min_v=1, max_v=max_w)
    d["traffic_source"] = _normalize_source_choice(d.get("traffic_source", st.get("traffic_source", "auto")))
    d["smart_link_mode"] = bool(d.get("smart_link_mode", False))
    d["max_clicks"] = _safe_int(d.get("max_clicks", 12), 12, min_v=1, max_v=50)
    if not isinstance(d.get("pacer"), dict):
        d["pacer"] = None
    return d


def load_profiles():
    if os.path.isfile(PROFILES_FILE):
        try:
            with open(PROFILES_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                valid = []
                for p in data:
                    if isinstance(p, dict) and p.get("name") and isinstance(p.get("cfg"), dict):
                        valid.append({"name": str(p["name"]), "cfg": _normalize_profile_cfg(p["cfg"])})
                return valid
        except Exception:
            pass
    return []


def save_profiles(profiles):
    try:
        with open(PROFILES_FILE, "w", encoding="utf-8") as f:
            json.dump(profiles, f, indent=2)
    except Exception:
        pass


def _prompt_social_browser_choice(current_val="auto", allow_back=False):
    norm_cur = _normalize_source_choice(current_val)
    if norm_cur == "auto":
        def_hint = "1"
    else:
        rev = {v: k for k, v in SOCIAL_NUMBER_MAP.items()}
        def_hint = ",".join(rev.get(a, a) for a in norm_cur)

    print(f"\n  {C.WHITE}{C.BOLD}Social Browser / App User-Agent (Auto vs Custom):{C.RESET}")
    print(f"    {C.GREEN}[1] Auto (Priority Mix){C.RESET}  {C.CYAN}[2] Facebook{C.RESET}   {C.MAGENTA}[3] Instagram{C.RESET}   {C.CYAN}[4] TikTok{C.RESET}")
    print(f"    {C.BLUE}[5] Messenger{C.RESET}            {C.WHITE}[6] X (Twitter){C.RESET} {C.GREEN}[7] Chrome{C.RESET}     {C.YELLOW}[8] Safari{C.RESET}")
    print(f"  {C.DIM}Tip: Enter '1' for Auto, OR pick 1 or multiple apps (e.g. '2' or '2,3,6' or 'fb,ig').{C.RESET}")
    ans = ask(C.YELLOW, "  Select Social Browser", def_hint, allow_back=allow_back)
    if allow_back and ans == BACK_TOKEN:
        return BACK_TOKEN
    return _normalize_source_choice(ans)


def open_settings_menu():
    while True:
        st = load_settings()
        tg_status = f"{C.GREEN}ON{C.RESET}" if load_telegram_config() else f"{C.DIM}OFF{C.RESET}"
        lib_ok, browser_ok, _ = get_playwright_status()
        pw_tag = f"{C.GREEN}Ready{C.RESET}" if (lib_ok and browser_ok) else f"{C.YELLOW}Setup Needed{C.RESET}"
        env_tag = "Android Termux" if _is_termux_env() else "Desktop PC"
        disp_str = "Headless (Silent)" if st["pw_headless"] else "Visible Window"
        src_val = st.get("traffic_source", "auto")
        src_disp = format_source_choice(src_val)

        print_section(f"[ SETTINGS — {env_tag.upper()} ]", C.BLUE)
        reveal_lines([
            f"  {C.CYAN}{C.BOLD}[1]{C.RESET} Engine         : {C.WHITE}{st['engine'].upper()}{C.RESET}",
            f"  {C.MAGENTA}{C.BOLD}[2]{C.RESET} Security Tier  : {C.YELLOW}{st['security_level'].upper()}{C.RESET} {C.DIM}(Light / Medium / High){C.RESET}",
            f"  {C.GREEN}{C.BOLD}[3]{C.RESET} PW Display     : {C.WHITE}{disp_str}{C.RESET}",
            f"  {C.CYAN}{C.BOLD}[4]{C.RESET} Parallel Tasks : {C.WHITE}{st['workers']}{C.RESET} {C.DIM}(1=Safe/Termux, 2+=Fast/PC){C.RESET}",
            f"  {C.YELLOW}{C.BOLD}[5]{C.RESET} Social Browser : {C.GREEN}{src_disp}{C.RESET}",
            f"  {C.BLUE}{C.BOLD}[6]{C.RESET} Telegram Alert : [{tg_status}]",
            f"  {C.YELLOW}{C.BOLD}[7]{C.RESET} PW Auto-Setup  : [{pw_tag}]",
            f"  {C.GREEN}{C.BOLD}[C]{C.RESET} Check Proxies  : {C.DIM}(Test Live/Dead & Latency){C.RESET}",
            f"  {C.DIM}[#] Back to Main Menu{C.RESET}",
        ], delay=0.02)
        print("")

        ch = ask(C.BLUE, "  Choose Setting", "#", allow_back=True).upper()
        if ch in (BACK_TOKEN, "#", "B", "BACK"):
            return

        if ch == "1":
            print(f"\n  {C.GREEN}[1]{C.RESET} Playwright (Real Browser)   {C.CYAN}[2]{C.RESET} HTTP / TLS-JA3 (Fast)")
            ans = ask(C.CYAN, "  Select Engine", "1" if st["engine"] == "playwright" else "2")
            st["engine"] = "urllib" if ans == "2" else "playwright"
            save_settings(st)
        elif ch == "2":
            print(f"\n  {C.GREEN}[1] Light{C.RESET}  — Fast, stealth OFF (for low-security pages)")
            print(f"  {C.YELLOW}[2] Medium{C.RESET} — Balanced speed + WebRTC & screen sync")
            print(f"  {C.RED}[3] High{C.RESET}   — Max stealth + full WebGL1/2 & hardware sync")
            ans = ask(C.YELLOW, "  Select Security Tier", "2")
            st["security_level"] = {"1": "light", "2": "medium", "3": "high"}.get(ans, "medium")
            save_settings(st)
        elif ch == "3":
            print(f"\n  {C.CYAN}[1]{C.RESET} Headless (Background)   {C.GREEN}[2]{C.RESET} Visible Window (Watch clicks live)")
            ans = ask(C.MAGENTA, "  Select Display", "1" if st["pw_headless"] else "2")
            st["pw_headless"] = (ans != "2")
            save_settings(st)
        elif ch == "4":
            max_w = 2
            ans = ask(C.CYAN, f"  Parallel tasks per batch (1-{max_w})", st["workers"])
            st["workers"] = _safe_int(ans, 1, min_v=1, max_v=max_w)
            save_settings(st)
        elif ch == "5":
            picked_src = _prompt_social_browser_choice(st.get("traffic_source", "auto"), allow_back=True)
            if picked_src != BACK_TOKEN:
                st["traffic_source"] = picked_src
                save_settings(st)
                print(f"  {C.GREEN}[SAVED]{C.RESET} Social Browser set to: {C.WHITE}{format_source_choice(picked_src)}{C.RESET}\n")
        elif ch == "6":
            configure_telegram_interactive()
        elif ch == "7":
            print_playwright_setup_guide()
        elif ch == "C":
            def_src = find_default_proxy_file()
            px_src = ask(C.MAGENTA, "  Proxy IP or .txt file to check", def_src, allow_back=True)
            if px_src != BACK_TOKEN and px_src.strip().lower() != "none":
                rep = status_step(f"Checking proxies from {px_src}...", run_proxy_health_check, px_src.strip(), 6.0, 6)
                print_proxy_check_report(rep)


def _build_profile_wizard(existing=None):
    st = load_settings()
    ex_cfg = _normalize_profile_cfg(existing.get("cfg")) if existing else {}
    def_name = existing.get("name", "") if existing else ""

    name = ask(C.MAGENTA, "  Profile Name (e.g. USA Offer Funnel)", def_name, allow_back=True)
    if name == BACK_TOKEN:
        return BACK_TOKEN
    name = name.strip() or f"Profile-{random.randint(100, 999)}"

    print(f"\n  {C.WHITE}Choose Profile Engine:{C.RESET} [1] Playwright  [2] HTTP/TLS")
    e_ans = ask(C.CYAN, "  Engine", "1" if ex_cfg.get("engine", st["engine"]) == "playwright" else "2", allow_back=True)
    if e_ans == BACK_TOKEN:
        return BACK_TOKEN
    p_engine = "urllib" if e_ans == "2" else "playwright"

    p_headless = True
    p_sec = ex_cfg.get("security_level", st["security_level"])
    if p_engine == "playwright":
        if not _is_termux_env():
            d_ans = ask(C.CYAN, "  Display: [1] Headless  [2] Visible", "1" if ex_cfg.get("pw_headless", st["pw_headless"]) else "2", allow_back=True)
            if d_ans == BACK_TOKEN:
                return BACK_TOKEN
            p_headless = (d_ans != "2")
        s_ans = ask(C.YELLOW, "  Security: [1] Light  [2] Medium  [3] High", {"light": "1", "medium": "2", "high": "3"}.get(p_sec, "2"), allow_back=True)
        if s_ans == BACK_TOKEN:
            return BACK_TOKEN
        p_sec = {"1": "light", "2": "medium", "3": "high"}.get(s_ans, "medium")

    max_w = 2
    w_ans = ask(C.CYAN, f"  Parallel Workers (1-{max_w})", ex_cfg.get("workers", st["workers"]), allow_back=True)
    if w_ans == BACK_TOKEN:
        return BACK_TOKEN
    p_workers = _safe_int(w_ans, 1, min_v=1, max_v=max_w)

    cur_src = ex_cfg.get("traffic_source", st.get("traffic_source", "auto"))
    p_source = _prompt_social_browser_choice(cur_src, allow_back=True)
    if p_source == BACK_TOKEN:
        return BACK_TOKEN

    def_m = "2" if ex_cfg.get("funnel_urls") else ("3" if isinstance(ex_cfg.get("pacer"), dict) else "1")
    print(f"\n  {C.WHITE}Campaign Type:{C.RESET} [1] Direct  [2] Multi-Step Funnel  [3] Smart Mode (Burst / Schedule)")
    m_ans = ask(C.GREEN, "  Select Type", def_m, allow_back=True)
    if m_ans == BACK_TOKEN:
        return BACK_TOKEN

    cfg = None
    if m_ans == "2":
        cfg = setup_funnel_config(engine=p_engine, pw_headless=p_headless, sec_level=p_sec, workers=p_workers, traffic_source=p_source, prefill=ex_cfg)
    elif m_ans == "3":
        cfg = setup_smart_mode_config(engine=p_engine, pw_headless=p_headless, sec_level=p_sec, workers=p_workers, traffic_source=p_source, prefill=ex_cfg)
    else:
        cfg = setup_run_config(engine=p_engine, pw_headless=p_headless, sec_level=p_sec, workers=p_workers, traffic_source=p_source, prefill=ex_cfg)

    if cfg == BACK_TOKEN or cfg is None:
        return BACK_TOKEN
    cfg["traffic_source"] = p_source
    return {"name": name, "cfg": _normalize_profile_cfg(cfg)}


def _edit_profile_terminal_interactive(profile_obj):
    """Terminal field-by-field Smart Profile Editor matching Telegram's Smart Profile Editor."""
    name = str(profile_obj.get("name") or "Profile").strip()
    draft = _normalize_profile_cfg(profile_obj.get("cfg"))
    orig_mode = (
        f"Multi-Step Funnel ({len(draft['funnel_urls'])} Steps)"
        if (draft.get("funnel_urls") and len(draft.get("funnel_urls")) >= 2)
        else (f"Smart Mode ({str(draft['pacer'].get('type', 'burst')).upper()})" if isinstance(draft.get("pacer"), dict) else "Direct URL")
    )

    while True:
        is_funnel = bool(draft.get("funnel_urls") and len(draft.get("funnel_urls")) >= 2)
        cur_mode = (
            f"Multi-Step Funnel ({len(draft['funnel_urls'])} Steps)"
            if is_funnel
            else (f"Smart Mode ({str(draft['pacer'].get('type', 'burst')).upper()})" if isinstance(draft.get("pacer"), dict) else "Direct URL")
        )
        mode_disp = cur_mode if cur_mode == orig_mode else f"{orig_mode} -> {cur_mode}"
        print_section(f"[ SMART PROFILE EDITOR: {name} ]", C.MAGENTA)
        lines = [
            f"  {C.CYAN}[1]{C.RESET} Profile Name   : {C.WHITE}{name}{C.RESET}",
            f"  {C.CYAN}[2]{C.RESET} Campaign Mode  : {C.YELLOW}{mode_disp}{C.RESET}",
            f"  {C.CYAN}[3]{C.RESET} Engine / Tier  : {C.WHITE}{draft.get('engine', 'playwright').upper()} | {draft.get('security_level', 'medium').upper()} | {'Headless' if draft.get('pw_headless', True) else 'Visible'}{C.RESET}",
            f"  {C.CYAN}[4]{C.RESET} Total Hits     : {C.WHITE}{draft.get('total', 10)}{C.RESET}",
            f"  {C.CYAN}[5]{C.RESET} Delay / Dwell  : {C.WHITE}Delay={draft.get('raw_delay', '1-10')} | Dwell={draft.get('final_dwell', '5-12')}{C.RESET}",
            f"  {C.CYAN}[6]{C.RESET} Workers / Src  : {C.WHITE}W={draft.get('workers', 1)} | {short_source_badge(draft.get('traffic_source', 'auto'))}{C.RESET}",
            f"  {C.CYAN}[7]{C.RESET} Proxy / Ref    : {C.WHITE}{draft.get('raw_proxy', 'none')} | Ref={draft.get('raw_ref', 'auto')}{C.RESET}",
        ]
        if is_funnel:
            lines.append(f"  {C.CYAN}[8]{C.RESET} Step Gap       : {C.WHITE}{draft.get('funnel_gap', '2-5')}s{C.RESET}")
            for s_i, st_v in enumerate(draft.get("funnel_urls") or [], 1):
                clean_sv = str(st_v).replace("click:", "", 1) if str(st_v).lower().startswith("click:") else str(st_v)
                lines.append(f"  {C.GREEN}[S{s_i}]{C.RESET} Step {s_i}        : {C.WHITE}{clean_sv}{C.RESET}")
            lines.append(f"  {C.YELLOW}[+]{C.RESET} Add Funnel Step   {C.RED}[-]{C.RESET} Remove Last Step")
        else:
            lines.append(f"  {C.CYAN}[8]{C.RESET} Target URL     : {C.WHITE}{(draft.get('urls') or [''])[0]}{C.RESET}")

        lines.append(f"\n  {C.GREEN}{C.BOLD}[S]{C.RESET} Save Profile   {C.DIM}[#] Cancel / Back   [Q] Exit Program{C.RESET}")
        reveal_lines(lines, delay=0.01)
        print("")

        ch = ask(C.MAGENTA, "  Select Field to Edit (or S to Save)", "S", allow_back=True, allow_quit=True).upper()
        if ch in (BACK_TOKEN, "#", "B", "BACK"):
            return BACK_TOKEN
        if ch == "S":
            return {"name": name, "cfg": _normalize_profile_cfg(draft)}
        if ch == "1":
            ans = ask(C.CYAN, "  New Profile Name", name)
            if ans.strip():
                name = ans.strip()
        elif ch == "2":
            print(f"  [1] Direct URL  [2] Multi-Step Funnel  [3] Smart Burst  [4] Timezone Schedule")
            m_c = ask(C.YELLOW, "  Select Mode", "1")
            base_u = (draft.get("urls") or ["https://example.com"])[0]
            if m_c == "2":
                if not draft.get("funnel_urls") or len(draft["funnel_urls"]) < 2:
                    draft["funnel_urls"] = [base_u, "auto"]
                draft["pacer"] = None
            elif m_c == "3":
                draft["funnel_urls"] = None
                draft["raw_delay"] = "burst"
                draft["pacer"] = SmartBurstPacer(total_target=_safe_int(draft.get("total", 10), 10, min_v=1)).to_dict()
            elif m_c == "4":
                draft["funnel_urls"] = None
                draft["raw_delay"] = "schedule"
                draft["pacer"] = TimezoneSchedulePacer(total_target=_safe_int(draft.get("total", 10), 10, min_v=1), duration_sec=86400.0, tz_name="America/New_York").to_dict()
            else:
                draft["funnel_urls"] = None
                draft["pacer"] = None
                if draft.get("raw_delay") in ("burst", "schedule"):
                    draft["raw_delay"] = DEFAULT_DELAY
        elif ch == "3":
            e_a = ask(C.CYAN, "  Engine: [1] Playwright  [2] HTTP/TLS", "1" if draft.get("engine") == "playwright" else "2")
            draft["engine"] = "urllib" if e_a == "2" else "playwright"
            s_a = ask(C.YELLOW, "  Security: [1] Light  [2] Medium  [3] High", {"light": "1", "medium": "2", "high": "3"}.get(draft.get("security_level", "medium"), "2"))
            draft["security_level"] = {"1": "light", "2": "medium", "3": "high"}.get(s_a, "medium")
            if draft["engine"] == "playwright" and not _is_termux_env():
                d_a = ask(C.CYAN, "  Display: [1] Headless  [2] Visible", "1" if draft.get("pw_headless", True) else "2")
                draft["pw_headless"] = (d_a != "2")
        elif ch == "4":
            draft["total"] = _safe_int(ask(C.GREEN, "  Total Hits", draft.get("total", 10)), draft.get("total", 10), min_v=1)
        elif ch == "5":
            draft["raw_delay"] = ask(C.YELLOW, "  Delay Between Hits", draft.get("raw_delay", "1-10")).strip() or DEFAULT_DELAY
            draft["final_dwell"] = ask(C.CYAN, "  Final Dwell Time", draft.get("final_dwell", "5-12")).strip() or DEFAULT_FINAL_DWELL
        elif ch == "6":
            draft["workers"] = _safe_int(ask(C.CYAN, "  Parallel Workers (1-2)", draft.get("workers", 1)), 1, min_v=1, max_v=2)
            picked = _prompt_social_browser_choice(draft.get("traffic_source", "auto"), allow_back=False)
            if picked != BACK_TOKEN:
                draft["traffic_source"] = picked
        elif ch == "7":
            px_res = _prompt_flexible_proxy_cli(draft.get("raw_proxy", "none"), is_profile=True)
            if px_res != BACK_TOKEN:
                draft["raw_proxy"] = px_res
            draft["raw_ref"] = ask(C.YELLOW, "  Referer URL(s) or 'auto'", draft.get("raw_ref", "auto")).strip() or "auto"
        elif ch == "8":
            if is_funnel:
                draft["funnel_gap"] = ask(C.YELLOW, "  Step-to-Step Gap (sec)", draft.get("funnel_gap", "2-5")).strip() or "2-5"
            else:
                u_in = ask(C.CYAN, "  Target URL", (draft.get("urls") or [""])[0]).strip()
                if u_in:
                    draft["urls"] = [u_in if u_in.startswith(("http://", "https://")) else "https://" + u_in]
        elif ch == "+" and is_funnel:
            f_l = list(draft.get("funnel_urls") or [])
            if len(f_l) < 10:
                new_st = ask(C.CYAN, f"  Step {len(f_l) + 1} Button Text(s) or URL", "auto")
                f_l.append(_classify_step_input(new_st) or "auto")
                draft["funnel_urls"] = f_l
        elif ch == "-" and is_funnel:
            f_l = list(draft.get("funnel_urls") or [])
            if len(f_l) > 2:
                f_l.pop()
                draft["funnel_urls"] = f_l
        elif ch.startswith("S") and ch[1:].isdigit() and is_funnel:
            s_idx = int(ch[1:]) - 1
            f_l = list(draft.get("funnel_urls") or [])
            if 0 <= s_idx < len(f_l):
                cur_sv = str(f_l[s_idx]).replace("click:", "", 1) if str(f_l[s_idx]).lower().startswith("click:") else str(f_l[s_idx])
                nv = ask(C.CYAN, f"  Step {s_idx + 1} Value", cur_sv).strip()
                if nv:
                    if s_idx == 0:
                        u_full = nv if nv.startswith(("http://", "https://")) else "https://" + nv
                        f_l[0] = u_full
                        draft["urls"] = [u_full]
                    else:
                        f_l[s_idx] = _classify_step_input(nv) or "auto"
                    draft["funnel_urls"] = f_l


def open_profiles_menu():
    """Returns a selected profile's `cfg` dict to run immediately, or None."""
    while True:
        profiles = load_profiles()
        print_section("[ SAVED PROFILES / PRESETS ]", C.MAGENTA)
        if not profiles:
            print(f"  {C.DIM}No saved profiles yet. Press [N] to create your first preset.{C.RESET}\n")
        else:
            lines = []
            for idx, prof in enumerate(profiles, 1):
                c = prof["cfg"]
                m_tag = f"{len(c['funnel_urls'])}-Step" if c.get("funnel_urls") else ("Smart" if isinstance(c.get("pacer"), dict) else "Direct")
                sec_tag = str(c.get("security_level", "medium")).upper()
                src_t = short_source_badge(c.get("traffic_source", "auto"))
                lines.append(f"  {C.GREEN}{C.BOLD}[{idx}]{C.RESET} {C.WHITE}{C.BOLD}{prof['name']}{C.RESET} {C.DIM}({m_tag} | {c.get('total', 10)}x | {src_t} | {sec_tag} | W:{c.get('workers', 1)}){C.RESET}")
            reveal_lines(lines, delay=0.02)
            print("")

        print(f"  {C.CYAN}{C.BOLD}[N]{C.RESET} Create New Profile   {C.YELLOW}{C.BOLD}[E]{C.RESET} Edit Profile   {C.RED}{C.BOLD}[D]{C.RESET} Delete Profile   {C.DIM}[#] Back{C.RESET}\n")
        ans = ask(C.MAGENTA, "  Select Profile # to RUN (or N/E/D/#)", "N" if not profiles else "1", allow_back=True).upper()

        if ans in (BACK_TOKEN, "#", "B", "BACK"):
            return None

        if ans == "N":
            created = _build_profile_wizard()
            if created and created != BACK_TOKEN:
                profiles.append(created)
                save_profiles(profiles)
                print(f"  {C.GREEN}[SAVED]{C.RESET} Profile '{created['name']}' created!\n")
            continue

        if ans == "E":
            if not profiles:
                continue
            pick = ask(C.YELLOW, f"  Enter Profile # to edit (1-{len(profiles)})", "1", allow_back=True)
            if pick == BACK_TOKEN:
                continue
            p_idx = _safe_int(pick, 0) - 1
            if 0 <= p_idx < len(profiles):
                updated = _edit_profile_terminal_interactive(profiles[p_idx])
                if updated and updated != BACK_TOKEN:
                    profiles[p_idx] = updated
                    save_profiles(profiles)
                    print(f"  {C.GREEN}[UPDATED]{C.RESET} Profile '{updated['name']}' saved!\n")
            continue

        if ans == "D":
            if not profiles:
                continue
            pick = ask(C.RED, f"  Enter Profile # to delete (1-{len(profiles)})", "", allow_back=True)
            if pick == BACK_TOKEN:
                continue
            p_idx = _safe_int(pick, 0) - 1
            if 0 <= p_idx < len(profiles):
                removed = profiles.pop(p_idx)
                save_profiles(profiles)
                print(f"  {C.YELLOW}[DELETED]{C.RESET} Removed '{removed['name']}'.\n")
            continue

        if ans.isdigit():
            p_idx = int(ans) - 1
            if 0 <= p_idx < len(profiles):
                chosen = profiles[p_idx]
                print(f"\n  {C.GREEN}{C.BOLD}▶ Launching Profile:{C.RESET} {C.WHITE}{chosen['name']}{C.RESET}")
                return _normalize_profile_cfg(chosen["cfg"])
        print(f"  {C.RED}Invalid selection.{C.RESET}\n")


# ==============================================================================
# PROXY & NETWORK HELPERS
# ==============================================================================
def _is_port(val):
    return val.isdigit() and 1 <= int(val) <= 65535


def _looks_like_host(val):
    return "." in val or val.lower() == "localhost"


def smart_parse_proxy(raw_str):
    s = raw_str.strip()
    if not s or s.lower() == "none":
        return ""
    scheme = "http"
    explicit_scheme = False
    lower = s.lower()
    for prefix in ("https://", "http://", "socks5h://", "socks5://"):
        if lower.startswith(prefix):
            scheme = "socks5" if prefix.startswith("socks5") else prefix.replace("://", "")
            s = s[len(prefix):].strip()
            explicit_scheme = True
            break
    else:
        m = re.match(r"^(https?|socks5h?|socks)\s+(.+)$", s, re.IGNORECASE)
        if m:
            proto = m.group(1).lower()
            scheme = "socks5" if proto.startswith("socks") else proto
            s = m.group(2).strip()
            explicit_scheme = True
    def _eff_scheme(port_s):
        if not explicit_scheme and str(port_s) in ("1080", "1081"):
            return "socks5"
        return scheme

    if "@" in s:
        left, right = s.split("@", 1)
        l_parts = left.split(":", 1)
        r_parts = right.split(":", 1)
        if len(r_parts) == 2 and _is_port(r_parts[1]) and _looks_like_host(r_parts[0]):
            return f"{_eff_scheme(r_parts[1])}://{left}@{r_parts[0]}:{r_parts[1]}"
        if len(l_parts) == 2 and _is_port(l_parts[1]) and _looks_like_host(l_parts[0]):
            return f"{_eff_scheme(l_parts[1])}://{right}@{l_parts[0]}:{l_parts[1]}"
        return f"{scheme}://{s}"
    if any(sep in s for sep in (" ", "|", ";")):
        parts = [p for p in re.split(r"[\s|;]+", s) if p]
    else:
        parts = s.split(":")
    if len(parts) == 2 and _is_port(parts[1]):
        return f"{_eff_scheme(parts[1])}://{parts[0]}:{parts[1]}"
    if len(parts) == 4:
        if _is_port(parts[1]) and _looks_like_host(parts[0]):
            return f"{_eff_scheme(parts[1])}://{parts[2]}:{parts[3]}@{parts[0]}:{parts[1]}"
        if _is_port(parts[3]) and _looks_like_host(parts[2]):
            return f"{_eff_scheme(parts[3])}://{parts[0]}:{parts[1]}@{parts[2]}:{parts[3]}"
    return f"{scheme}://{s}"


def _looks_like_proxy_line(line):
    s = line.strip()
    if not s or s.startswith("#"):
        return False
    lower = s.lower()
    if lower.startswith(("http://", "https://", "socks5://", "socks5h://", "socks5 ", "http ")):
        return True
    if re.search(r"[A-Za-z0-9.-]+\.[A-Za-z0-9-]+:\d{2,5}", s):
        return True
    if re.search(r"\d{1,3}(?:\.\d{1,3}){3}[:\s]+\d{2,5}", s):
        return True
    return False


def _file_has_proxies(filepath):
    try:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            checked = 0
            for line in f:
                s = line.strip()
                if not s or s.startswith("#"):
                    continue
                checked += 1
                if _looks_like_proxy_line(s):
                    return True
                if checked >= 10:
                    break
    except Exception:
        pass
    return False


def _ensure_proxies_dir():
    try:
        os.makedirs(PROXIES_DIR, exist_ok=True)
    except Exception:
        pass
    return PROXIES_DIR


def _sanitize_proxy_filename(raw_name, fallback_prefix="tg_mix"):
    base = os.path.basename(str(raw_name or "").strip())
    if base.lower().endswith(".txt"):
        base = base[:-4]
    cleaned = re.sub(r"[^A-Za-z0-9._ -]+", "_", base).strip().strip(".")
    cleaned = re.sub(r"\s+", "_", cleaned)
    if not cleaned:
        cleaned = f"{fallback_prefix}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}"
    return f"{cleaned[:60]}.txt"


def rename_proxy_file_safe(old_rel_path, desired_name):
    """Renames a saved proxy file inside `proxies/` to user's chosen name (e.g. `Indonesia.id_proxies.txt`)."""
    _ensure_proxies_dir()
    old_abs = old_rel_path if os.path.isabs(old_rel_path) else os.path.join(BASE_DIR, old_rel_path)
    if not os.path.isfile(old_abs):
        return old_rel_path
    new_fname = _sanitize_proxy_filename(desired_name)
    new_abs = os.path.join(PROXIES_DIR, new_fname)
    if os.path.abspath(old_abs) == os.path.abspath(new_abs):
        return os.path.relpath(new_abs, BASE_DIR).replace("\\", "/")
    if os.path.exists(new_abs):
        stem = new_fname[:-4]
        new_fname = f"{stem}_{datetime.datetime.now().strftime('%H%M%S')}.txt"
        new_abs = os.path.join(PROXIES_DIR, new_fname)
    try:
        os.replace(old_abs, new_abs)
        return os.path.relpath(new_abs, BASE_DIR).replace("\\", "/")
    except Exception:
        return old_rel_path


def delete_proxy_file_safe(rel_or_abs_path):
    """Safely deletes a detected proxy .txt file and returns (ok, deleted_rel_path)."""
    raw_p = str(rel_or_abs_path or "").strip()
    if not raw_p or raw_p.lower() == "none":
        return False, raw_p
    target_abs = raw_p if os.path.isabs(raw_p) else os.path.join(BASE_DIR, raw_p)
    if not os.path.isfile(target_abs) or not target_abs.lower().endswith(".txt"):
        return False, raw_p
    try:
        os.remove(target_abs)
        return True, raw_p
    except Exception:
        return False, raw_p


def extract_and_save_pasted_proxies(raw_text, append_to_file="", custom_filename=""):
    """
    Extracts single or multi-line proxies pasted in Telegram chat (any format:
    ip:port, ip:port:user:pass, user:pass@ip:port, http://, socks5://),
    deduplicates them, and saves/appends into `proxies/<file>.txt`.
    Returns (saved_rel_path, added_count, total_in_file, country_summary_str) or ("", 0, 0, "").
    """
    txt = str(raw_text or "").strip()
    if not txt:
        return "", 0, 0, ""

    raw_tokens = []
    for line in txt.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if "," in s and not s.startswith(("http://", "https://", "socks5://", "socks5h://")):
            for part in s.split(","):
                if part.strip():
                    raw_tokens.append(part.strip())
        else:
            raw_tokens.append(s)

    valid_parsed = []
    seen_new = set()
    for tok in raw_tokens:
        if not _looks_like_proxy_line(tok):
            continue
        p_url = smart_parse_proxy(tok)
        if p_url and p_url not in seen_new:
            seen_new.add(p_url)
            valid_parsed.append(p_url)

    if not valid_parsed:
        return "", 0, 0, ""

    _ensure_proxies_dir()
    if append_to_file:
        cand_fp = append_to_file if os.path.isabs(append_to_file) else os.path.join(BASE_DIR, append_to_file)
        if os.path.isfile(cand_fp):
            target_fp = cand_fp
        else:
            fname = _sanitize_proxy_filename(custom_filename) if custom_filename else f"tg_mix_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
            target_fp = os.path.join(PROXIES_DIR, fname)
    else:
        fname = _sanitize_proxy_filename(custom_filename) if custom_filename else f"tg_mix_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        target_fp = os.path.join(PROXIES_DIR, fname)

    existing_urls = []
    existing_set = set()
    if os.path.isfile(target_fp):
        try:
            with open(target_fp, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    s_l = line.strip()
                    if s_l and not s_l.startswith("#"):
                        existing_urls.append(s_l)
                        existing_set.add(smart_parse_proxy(s_l) or s_l)
        except Exception:
            pass

    added = 0
    for p_u in valid_parsed:
        if p_u not in existing_set:
            existing_urls.append(p_u)
            existing_set.add(p_u)
            added += 1

    try:
        with open(target_fp, "w", encoding="utf-8") as f:
            f.write("\n".join(existing_urls) + "\n")
    except Exception:
        return "", 0, 0, ""

    cc_counts = {}
    for p_u in existing_urls:
        cc = extract_country_from_proxy(p_u) or "MIX"
        cc_counts[cc] = cc_counts.get(cc, 0) + 1
    cc_summary = ", ".join(f"{k}:{v}" for k, v in sorted(cc_counts.items(), key=lambda x: -x[1])[:6])
    rel_path = os.path.relpath(target_fp, BASE_DIR).replace("\\", "/")
    return rel_path, added, len(existing_urls), cc_summary


def find_default_proxy_file(search_dirs=None):
    _ensure_proxies_dir()
    if search_dirs is None:
        search_dirs = [PROXIES_DIR, os.getcwd()]
        if os.path.abspath(BASE_DIR) != os.path.abspath(os.getcwd()):
            search_dirs.append(BASE_DIR)
    for d in search_dirs:
        if not os.path.isdir(d):
            continue
        for name in ("proxies.txt", "proxy.txt"):
            fp = os.path.join(d, name)
            if os.path.isfile(fp) and _file_has_proxies(fp):
                return os.path.relpath(fp, BASE_DIR).replace("\\", "/")
    for d in search_dirs:
        if not os.path.isdir(d):
            continue
        try:
            txt_candidates = [fn for fn in os.listdir(d) if fn.lower().endswith(".txt")]
            txt_candidates.sort(key=lambda fn: os.path.getmtime(os.path.join(d, fn)), reverse=True)
            for fname in txt_candidates:
                fp = os.path.join(d, fname)
                if os.path.isfile(fp) and _file_has_proxies(fp):
                    return os.path.relpath(fp, BASE_DIR).replace("\\", "/")
        except Exception:
            pass
    return "none"


ASIA_COUNTRIES = {
    "BD", "IN", "PK", "ID", "TH", "VN", "PH", "MY", "SG", "JP", "KR",
    "CN", "TW", "HK", "AE", "SA", "IL",
}


def detect_proxy_provider(proxy_url, source_hint=""):
    blob = f"{proxy_url} {source_hint}".lower()
    if "nodemaven" in blob:
        return "NodeMaven"
    if "thordata" in blob or "thor" in blob:
        return "ThorData"
    if "clickproxy" in blob or "click" in blob:
        return "ClickProxy"
    if "loki" in blob:
        return "Loki"
    if source_hint:
        base = os.path.splitext(os.path.basename(str(source_hint)))[0].strip()
        if base and base.lower() not in ("proxies", "proxy", "list", "none"):
            return base[:18]
    parsed = urllib.parse.urlsplit(proxy_url or "")
    host = (parsed.hostname or "").split(".")[0]
    return host[:16] if host else "Custom"


def classify_proxy_region(country_code):
    cc = (country_code or "").upper()
    if cc == "UK":
        cc = "GB"
    if cc in TIER1_WEST:
        return "TIER1"
    if cc in EUROPE_REGIONS:
        return "EUROPE"
    if cc in ASIA_COUNTRIES:
        return "ASIA"
    return "OTHER"


def parse_proxy_entries_with_meta(raw_proxy):
    raw = str(raw_proxy or "").strip().strip('"').strip("'")
    if not raw or raw.lower() == "none":
        return []

    sources = [x.strip().strip('"').strip("'") for x in raw.split(",") if x.strip()]
    entries = []
    seen = set()

    for src in sources:
        region_filter = ""
        provider_filter = ""
        clean_src = src

        if "@" in src and not os.path.isfile(src):
            left_part, right_part = src.rsplit("@", 1)
            if right_part.strip().upper() in ("US", "GB", "UK", "CA", "DE", "BD", "IN", "TH", "VN", "ID", "SG", "ASIA", "TIER1", "EU", "EUROPE"):
                clean_src = left_part.strip()
                region_filter = right_part.strip().upper()
                if region_filter == "UK":
                    region_filter = "GB"
                elif region_filter == "EU":
                    region_filter = "EUROPE"
            elif os.path.isfile(left_part.strip()) or os.path.isfile(os.path.join(BASE_DIR, left_part.strip())):
                clean_src = left_part.strip()
                provider_filter = right_part.strip().lower()

        script_rel = os.path.join(BASE_DIR, clean_src)
        file_path = clean_src if os.path.isfile(clean_src) else (script_rel if os.path.isfile(script_rel) else "")

        line_items = []
        if file_path:
            try:
                with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        s_line = line.strip()
                        if s_line and not s_line.startswith("#"):
                            line_items.append(s_line)
            except Exception:
                pass
        else:
            if _looks_like_proxy_line(clean_src):
                line_items.append(clean_src)

        for item in line_items:
            p_url = smart_parse_proxy(item)
            if not p_url or p_url in seen:
                continue
            prov = detect_proxy_provider(p_url, file_path or clean_src)
            cc = extract_country_from_proxy(p_url)
            reg = classify_proxy_region(cc)

            if provider_filter and provider_filter not in prov.lower():
                continue
            if region_filter:
                if region_filter in ("ASIA", "TIER1", "EUROPE"):
                    if reg != region_filter:
                        continue
                else:
                    if cc != region_filter:
                        continue

            seen.add(p_url)
            entries.append({
                "url": p_url,
                "provider": prov,
                "country": cc,
                "region": reg,
            })

    return entries


def build_balanced_provider_pool(entries):
    if not entries:
        return []
    by_prov = {}
    order = []
    for e in entries:
        pv = e["provider"]
        if pv not in by_prov:
            by_prov[pv] = []
            order.append(pv)
        by_prov[pv].append(e["url"])
    for pv in order:
        random.shuffle(by_prov[pv])
    balanced = []
    max_len = max(len(v) for v in by_prov.values())
    for idx in range(max_len):
        for pv in order:
            if idx < len(by_prov[pv]):
                balanced.append(by_prov[pv][idx])
    return balanced


def load_proxies(raw_proxy):
    entries = parse_proxy_entries_with_meta(raw_proxy)
    return build_balanced_provider_pool(entries)


def _check_single_proxy_worker(proxy_url, timeout=6.0):
    """Checks whether a single proxy can reach a lightweight endpoint and measures latency."""
    start = time.perf_counter()
    test_url = "http://ip-api.com/json/?fields=status,query,countryCode"
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        if proxy_url.startswith("socks5"):
            status, reason, raw_body = fetch_via_socks5(test_url, headers, proxy_url, timeout=timeout)
            ms = round((time.perf_counter() - start) * 1000, 1)
            ok = isinstance(status, int) and 200 <= status < 400
            cc = extract_country_from_proxy(proxy_url) or ""
            ip_val = mask_proxy(proxy_url)
            try:
                parsed = json.loads((raw_body or b"").decode("utf-8", errors="ignore"))
                if parsed.get("countryCode"):
                    cc = str(parsed["countryCode"]).upper()
                if parsed.get("query"):
                    ip_val = str(parsed["query"])
            except Exception:
                pass
            return {
                "proxy": proxy_url,
                "masked": mask_proxy(proxy_url),
                "ok": ok,
                "status": status,
                "ms": ms,
                "country": cc or "?",
                "ip": ip_val,
                "error": "" if ok else str(reason)[:60],
            }

        opener, proxy_auth = build_opener(proxy_url)
        req_headers = dict(headers)
        if proxy_auth:
            req_headers["Proxy-Authorization"] = proxy_auth
        req = urllib.request.Request(test_url, headers=req_headers, method="GET")
        with opener.open(req, timeout=timeout) as resp:
            body_txt = resp.read().decode("utf-8", errors="ignore")
            ms = round((time.perf_counter() - start) * 1000, 1)
            ok = isinstance(resp.status, int) and 200 <= resp.status < 400
            cc = extract_country_from_proxy(proxy_url) or ""
            ip_val = mask_proxy(proxy_url)
            try:
                parsed = json.loads(body_txt)
                if parsed.get("countryCode"):
                    cc = str(parsed["countryCode"]).upper()
                if parsed.get("query"):
                    ip_val = str(parsed["query"])
            except Exception:
                pass
            return {
                "proxy": proxy_url,
                "masked": mask_proxy(proxy_url),
                "ok": ok,
                "status": resp.status,
                "ms": ms,
                "country": cc or "?",
                "ip": ip_val,
                "error": "" if ok else str(resp.reason)[:60],
            }
    except Exception as ex:
        ms = round((time.perf_counter() - start) * 1000, 1)
        return {
            "proxy": proxy_url,
            "masked": mask_proxy(proxy_url),
            "ok": False,
            "status": "DEAD",
            "ms": ms,
            "country": extract_country_from_proxy(proxy_url) or "?",
            "ip": "-",
            "error": ex.__class__.__name__,
        }


def run_proxy_health_check(raw_proxy, timeout=6.0, max_workers=6):
    """Tests all proxies in `raw_proxy` concurrently and returns summary + per-proxy results."""
    entries = parse_proxy_entries_with_meta(raw_proxy)
    urls = [e["url"] for e in entries]
    if not urls:
        return {
            "total": 0,
            "live_count": 0,
            "dead_count": 0,
            "avg_ms": 0.0,
            "live_proxies": [],
            "results": [],
        }

    workers_n = max(1, min(int(max_workers), len(urls), 10))
    results = []
    with ThreadPoolExecutor(max_workers=workers_n) as pool:
        futs = [pool.submit(_check_single_proxy_worker, u, timeout) for u in urls]
        for f in as_completed(futs):
            results.append(f.result())

    order_map = {u: idx for idx, u in enumerate(urls)}
    results.sort(key=lambda r: order_map.get(r["proxy"], 999999))

    live_items = [r for r in results if r["ok"]]
    dead_items = [r for r in results if not r["ok"]]
    latencies = [r["ms"] for r in live_items if isinstance(r.get("ms"), (int, float))]
    avg_ms = round(sum(latencies) / len(latencies), 1) if latencies else 0.0

    return {
        "total": len(results),
        "live_count": len(live_items),
        "dead_count": len(dead_items),
        "avg_ms": avg_ms,
        "live_proxies": [r["proxy"] for r in live_items],
        "results": results,
    }


def print_proxy_check_report(report):
    """Renders a clean ANSI terminal report of proxy health check results."""
    tot = report.get("total", 0)
    live_n = report.get("live_count", 0)
    dead_n = report.get("dead_count", 0)
    avg_ms = report.get("avg_ms", 0.0)
    results = report.get("results") or []

    print_section(f"[ PROXY CHECK REPORT — LIVE:{live_n} / DEAD:{dead_n} ]", C.CYAN)
    if tot == 0:
        print(f"  {C.YELLOW}No proxies found to check.{C.RESET}\n")
        return
    print(f"  {C.GREEN}{C.BOLD}Live: {live_n}{C.RESET} | {C.RED}{C.BOLD}Dead: {dead_n}{C.RESET} | {C.WHITE}Total: {tot}{C.RESET} | {C.CYAN}Avg Latency: {avg_ms}ms{C.RESET}\n")
    lines = []
    for idx, r in enumerate(results[:25], 1):
        badge = f"{C.GREEN}[LIVE]{C.RESET}" if r["ok"] else f"{C.RED}[DEAD]{C.RESET}"
        cc = r.get("country", "?")
        ms = r.get("ms", 0.0)
        extra = f"{GEO_COLOR}{cc}{C.RESET} | {C.CYAN}{ms}ms{C.RESET}" if r["ok"] else f"{C.DIM}{r.get('error', 'Failed')}{C.RESET}"
        lines.append(f"  {C.DIM}{idx:2d}.{C.RESET} {badge} {C.WHITE}{r['masked']}{C.RESET} — {extra}")
    if len(results) > 25:
        lines.append(f"  {C.DIM}... and {len(results) - 25} more proxies tested.{C.RESET}")
    reveal_lines(lines, delay=0.015)
    print("")
    if "_REMOTE_CTRL" in globals() and _REMOTE_CTRL.enabled and _REMOTE_CTRL.tg:
        try:
            tg_lines = [
                f"🩺 <b>Proxy Check Report</b>",
                f"• ✅ <b>Live:</b> <code>{live_n}</code> | ❌ <b>Dead:</b> <code>{dead_n}</code> | 📊 <b>Total:</b> <code>{tot}</code>",
                f"• ⚡ <b>Avg Latency:</b> <code>{avg_ms}ms</code>",
            ]
            for r in results[:10]:
                ic = "✅" if r["ok"] else "❌"
                det = f"{r.get('country', '?')}, {r.get('ms', 0)}ms" if r["ok"] else str(r.get("error", "Failed"))
                tg_lines.append(f"  {ic} <code>{_tg_esc(r['masked'])}</code> ({_tg_esc(det)})")
            send_telegram_message(_REMOTE_CTRL.tg["bot_token"], _REMOTE_CTRL.tg["chat_id"], "\n".join(tg_lines))
        except Exception:
            pass


def scan_termux_txt_files(keyword=""):
    _ensure_proxies_dir()
    home = os.path.expanduser("~")
    search_roots = [
        PROXIES_DIR,
        os.getcwd(),
        BASE_DIR,
        os.path.join(home, "storage", "downloads"),
        os.path.join(home, "storage", "shared"),
        os.path.join(home, "storage", "documents"),
        home,
    ]
    found = []
    seen_real = set()
    kw = (keyword or "").strip().lower()

    for root in search_roots:
        if not root or not os.path.isdir(root):
            continue
        try:
            for fname in sorted(os.listdir(root)):
                if not fname.lower().endswith(".txt"):
                    continue
                fp = os.path.join(root, fname)
                if not os.path.isfile(fp):
                    continue
                real_p = os.path.realpath(fp)
                if real_p in seen_real:
                    continue
                if kw and kw not in fname.lower() and kw not in root.lower():
                    continue
                seen_real.add(real_p)
                try:
                    sz = os.path.getsize(fp)
                except Exception:
                    sz = 0
                found.append({"path": fp, "name": fname, "dir": root, "size": sz})
        except Exception:
            continue
    return found


def prompt_proxy_source_interactive(default_val="none", allow_back=True):
    if not _is_termux_env():
        return ask(C.MAGENTA, "  5. Proxy IP, .txt file(s), or 'none'", default_val, allow_back=allow_back)

    print(f"\n  {C.CYAN}{C.BOLD}[ TERMUX PROXY PICKER ]{C.RESET}  {C.DIM}(Scan folders or type path/keyword){C.RESET}")
    print(f"  {C.GREEN}[S]{C.RESET} Scan & pick .txt files   {C.YELLOW}[D]{C.RESET} Use default ({default_val})   {C.DIM}[N] None{C.RESET}")
    choice = ask(C.MAGENTA, "  5. Proxy source or option", default_val, allow_back=allow_back)
    if choice == BACK_TOKEN:
        return BACK_TOKEN
    if choice.strip().upper() == "D":
        return default_val
    if choice.strip().upper() == "N":
        return "none"
    if choice.strip().upper() == "S":
        kw = ask(C.CYAN, "  Filter keyword (Enter=all .txt)", "", allow_back=True)
        if kw == BACK_TOKEN:
            return default_val
        files = scan_termux_txt_files(keyword="" if kw == "" else kw)
        if not files:
            print(f"  {C.YELLOW}[INFO]{C.RESET} No .txt files found. Tip: run 'termux-setup-storage' or enter manual path.")
            return ask(C.MAGENTA, "  Enter proxy file path", default_val, allow_back=allow_back)
        print("")
        for idx, item in enumerate(files[:25], 1):
            short_d = item["dir"].replace(os.path.expanduser("~"), "~")
            print(f"    {C.GREEN}[{idx}]{C.RESET} {C.WHITE}{item['name']}{C.RESET} {C.DIM}({short_d} | {item['size']}B){C.RESET}")
        pick = ask(C.YELLOW, f"  Pick # (comma-separated for multiple, e.g. 1,2)", "1", allow_back=True)
        if pick == BACK_TOKEN:
            return default_val
        picked_paths = []
        for tok in pick.split(","):
            t = tok.strip()
            if t.isdigit():
                pos = int(t) - 1
                if 0 <= pos < len(files[:25]):
                    p_sel = files[pos]["path"]
                    if p_sel not in picked_paths:
                        picked_paths.append(p_sel)
        if picked_paths:
            reg_ans = ask(C.CYAN, "  Filter country/region? (all/US/ASIA/TIER1/EU)", "all", allow_back=False).strip().upper()
            if reg_ans and reg_ans not in ("ALL", "ANY", "NONE"):
                return ",".join(f"{p}@{reg_ans}" for p in picked_paths)
            return ",".join(picked_paths)
    return choice


def mask_proxy(proxy_url):
    if not proxy_url:
        return "Direct"
    parsed = urllib.parse.urlsplit(proxy_url)
    return f"{parsed.scheme}://{parsed.hostname}:{parsed.port}" if parsed.port else (parsed.hostname or "Proxy")


def _socks5_connect(proxy_host, proxy_port, target_host, target_port, username=None, password=None, timeout=15):
    sock = socket.create_connection((proxy_host, proxy_port), timeout=timeout)
    sock.sendall(b"\x05\x02\x00\x02" if username is not None else b"\x05\x01\x00")
    ver, method = sock.recv(2)
    if ver != 5 or method == 0xFF:
        sock.close()
        raise ConnectionError("SOCKS5 handshake rejected")
    if method == 0x02:
        u = (username or "").encode("utf-8")
        p = (password or "").encode("utf-8")
        sock.sendall(bytes([1, len(u)]) + u + bytes([len(p)]) + p)
        _, auth_status = sock.recv(2)
        if auth_status != 0:
            sock.close()
            raise PermissionError("SOCKS5 authentication failed")
    host_bytes = target_host.encode("utf-8")
    sock.sendall(b"\x05\x01\x00\x03" + bytes([len(host_bytes)]) + host_bytes + struct.pack("!H", target_port))
    resp = sock.recv(4)
    if len(resp) < 4 or resp[1] != 0:
        sock.close()
        raise ConnectionError("SOCKS5 connect failed")
    atyp = resp[3]
    if atyp == 1:
        sock.recv(6)
    elif atyp == 3:
        sock.recv(sock.recv(1)[0] + 2)
    elif atyp == 4:
        sock.recv(18)
    return sock


def fetch_via_socks5(url, headers, proxy_url, timeout=15):
    p = urllib.parse.urlsplit(proxy_url)
    u = urllib.parse.urlsplit(url)
    is_https = u.scheme.lower() == "https"
    t_host = u.hostname
    t_port = u.port or (443 if is_https else 80)
    path = (u.path or "/") + (f"?{u.query}" if u.query else "")
    user = urllib.parse.unquote(p.username) if p.username is not None else None
    pwd = urllib.parse.unquote(p.password or "") if p.username is not None else None
    sock = _socks5_connect(p.hostname, p.port or 1080, t_host, t_port, user, pwd, timeout)
    if is_https:
        sock = ssl.create_default_context().wrap_socket(sock, server_hostname=t_host)
    conn = http.client.HTTPSConnection(t_host, t_port, timeout=timeout) if is_https else http.client.HTTPConnection(t_host, t_port, timeout=timeout)
    conn.sock = sock
    conn.request("GET", path, headers=headers)
    resp = conn.getresponse()
    body = resp.read()
    conn.close()
    return resp.status, resp.reason, body


# ==============================================================================
# SMART PLAYWRIGHT + TERMUX CHROMIUM + STEALTH STATUS & AUTO-INSTALLER
# ==============================================================================
def _ensure_termux_nodejs_path():
    if not _is_termux_env():
        return os.environ.get("PLAYWRIGHT_NODEJS_PATH", "")
    existing = os.environ.get("PLAYWRIGHT_NODEJS_PATH", "").strip()
    if existing and os.path.isfile(existing):
        return existing
    for cand in (
        shutil.which("node"),
        "/data/data/com.termux/files/usr/bin/node",
        "/data/data/com.termux/files/usr/bin/nodejs",
    ):
        if cand and os.path.isfile(cand):
            os.environ["PLAYWRIGHT_NODEJS_PATH"] = cand
            return cand
    return ""


def _find_termux_chromium():
    if not _is_termux_env():
        return ""
    _ensure_termux_nodejs_path()
    for candidate in ("chromium", "chromium-browser", "/data/data/com.termux/files/usr/bin/chromium", "/data/data/com.termux/files/usr/bin/chromium-browser"):
        found = shutil.which(candidate) if not candidate.startswith("/") else (candidate if os.path.isfile(candidate) else "")
        if found:
            return found
    return ""


def get_playwright_status():
    if not PLAYWRIGHT_AVAILABLE:
        return False, False, "Playwright library not installed"
    if _find_termux_chromium():
        return True, True, "Termux Chromium Ready"
    try:
        with sync_playwright() as pw:
            exe = pw.chromium.executable_path
            if exe and os.path.isfile(exe):
                return True, True, "Playwright & Chromium Ready"
    except Exception:
        pass
    return True, False, "Chromium browser missing"


def _run_install_cmd(cmd, step_title):
    print(f"\n  {C.CYAN}{C.BOLD}▶ {step_title}{C.RESET}")
    print(f"  {C.DIM}$ {' '.join(cmd) if isinstance(cmd, list) else cmd}{C.RESET}\n")
    try:
        proc = subprocess.run(cmd, shell=isinstance(cmd, str))
        if proc.returncode == 0:
            print(f"  {C.GREEN}✓ Completed: {step_title}{C.RESET}")
            return True
        print(f"  {C.RED}✗ Failed (exit code {proc.returncode}): {step_title}{C.RESET}")
        return False
    except Exception as e:
        print(f"  {C.RED}✗ Error: {e}{C.RESET}")
        return False


def auto_install_playwright():
    global PLAYWRIGHT_AVAILABLE, STEALTH_AVAILABLE, sync_playwright, PWTimeout, stealth_sync
    print_section("[ AUTO-INSTALL PLAYWRIGHT & CHROMIUM ]", C.CYAN)
    is_termux = _is_termux_env()

    if is_termux:
        print(f"  {C.YELLOW}Environment:{C.RESET} Android Termux (ARM64 Optimized)")
        steps = [
            ("Step 1/3: Repairing dpkg & installing Termux Chromium", "dpkg --configure -a || true; pkg update -y && pkg install -y x11-repo && pkg install -y chromium python python-greenlet procps"),
            ("Step 2/3: Installing playwright-stealth & amv-playwright", [sys.executable, "-m", "pip", "install", "--upgrade", "playwright-stealth", "amv-playwright"]),
            ("Step 3/3: Linking Termux Chromium", "amv-playwright-install || true"),
        ]
    else:
        print(f"  {C.YELLOW}Environment:{C.RESET} Desktop PC ({sys.platform})")
        steps = [
            ("Step 1/2: Installing Playwright & Stealth via pip", [sys.executable, "-m", "pip", "install", "--upgrade", "pip", "playwright", "playwright-stealth"]),
        ]
        if sys.platform.startswith("linux"):
            steps.append(("Step 2/2: Installing Chromium + system deps", [sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"]))
        else:
            steps.append(("Step 2/2: Downloading Chromium browser", [sys.executable, "-m", "playwright", "install", "chromium"]))

    for title, cmd in steps:
        if not _run_install_cmd(cmd, title):
            print(f"\n  {C.RED}[INSTALL INCOMPLETE]{C.RESET} Check internet or run manually.\n")
            return False

    try:
        from playwright.sync_api import sync_playwright as _sp, TimeoutError as _pwt
        sync_playwright = _sp
        PWTimeout = _pwt
        PLAYWRIGHT_AVAILABLE = True
    except Exception as e:
        print(f"\n  {C.RED}[IMPORT ERROR]{C.RESET} {e}\n")
        return False

    stealth_sync = _resolve_stealth_callable()
    STEALTH_AVAILABLE = callable(stealth_sync)

    lib_ok, browser_ok, msg = get_playwright_status()
    if lib_ok and browser_ok:
        print(f"\n  {C.GREEN}{C.BOLD}[SUCCESS] Playwright & Chromium installed and active!{C.RESET}\n")
        return True
    print(f"\n  {C.YELLOW}[NOTICE]{C.RESET} {msg}. Try restarting script.\n")
    return False


def print_playwright_setup_guide():
    print_section("[ PLAYWRIGHT SETUP & AUTO-INSTALL ]", C.YELLOW)
    lib_ok, browser_ok, status_msg = get_playwright_status()
    lib_tag = f"{C.GREEN}Installed{C.RESET}" if lib_ok else f"{C.RED}Missing{C.RESET}"
    br_tag = f"{C.GREEN}Installed{C.RESET}" if browser_ok else f"{C.RED}Missing{C.RESET}"
    st_tag = f"{C.GREEN}Installed{C.RESET}" if STEALTH_AVAILABLE else f"{C.YELLOW}Missing{C.RESET}"
    print(f"  1. Playwright Library : {lib_tag}")
    print(f"  2. Chromium Browser   : {br_tag}")
    print(f"  3. Playwright Stealth : {st_tag}")
    print(f"  Status                : {C.CYAN}{status_msg}{C.RESET}\n")

    if lib_ok and browser_ok and STEALTH_AVAILABLE:
        print(f"  {C.GREEN}Everything is ready to use!{C.RESET}\n")
        return True

    ans = ask(C.GREEN, "  Auto-install missing components now? (y/n)", "y")
    if ans.lower() in ("y", "yes", "1"):
        return auto_install_playwright()

    print(f"\n  {C.DIM}Manual PC commands:{C.RESET}")
    print(f"    pip install playwright playwright-stealth")
    print(f"    playwright install chromium\n")
    return False


def check_playwright_or_warn():
    lib_ok, browser_ok, _ = get_playwright_status()
    if lib_ok and browser_ok:
        return True
    print(f"\n  {C.RED}{C.BOLD}[PLAYWRIGHT / CHROMIUM NOT READY]{C.RESET}")
    return print_playwright_setup_guide()


# ==============================================================================
# AUTO VERSION CHECK & GEO-IP + FULL DEVICE FINGERPRINT PROFILES
# ==============================================================================
DEFAULT_VERSIONS = {
    "chrome": ["157.0.8051.84", "158.0.8102.64", "159.0.8154.58"],
    "facebook": ["587.0.0.39.55", "588.0.0.42.55", "589.0.0.103.55"],
    "messenger": ["587.0.0.51.95", "588.0.0.63.96", "589.0.0.118.98"],
    "instagram": ["457.0.0.55.73", "458.0.0.39.54", "459.0.0.0.46"],
    "tiktok": ["48.0.3", "48.0.4", "48.1.3"],
    "x": ["11.12.0-release.0", "11.14.1-release.0", "11.16.0-release.0"],
}

COUNTRY_LOCALES = {
    "US": ("en_US", "en", "en-US,en;q=0.9", "America/New_York"),
    "GB": ("en_GB", "en", "en-GB,en;q=0.9", "Europe/London"),
    "UK": ("en_GB", "en", "en-GB,en;q=0.9", "Europe/London"),
    "CA": ("en_CA", "en", "en-CA,en;q=0.9,fr-CA;q=0.7", "America/Toronto"),
    "AU": ("en_AU", "en", "en-AU,en;q=0.9", "Australia/Sydney"),
    "NZ": ("en_NZ", "en", "en-NZ,en;q=0.9", "Pacific/Auckland"),
    "IE": ("en_IE", "en", "en-IE,en;q=0.9", "Europe/Dublin"),
    "NL": ("nl_NL", "nl", "nl-NL,nl;q=0.9,en;q=0.8", "Europe/Amsterdam"),
    "BE": ("nl_BE", "nl", "nl-BE,nl;q=0.9,fr-BE;q=0.8,en;q=0.7", "Europe/Brussels"),
    "DE": ("de_DE", "de", "de-DE,de;q=0.9,en;q=0.8", "Europe/Berlin"),
    "AT": ("de_AT", "de", "de-AT,de;q=0.9,en;q=0.8", "Europe/Vienna"),
    "CH": ("de_CH", "de", "de-CH,de;q=0.9,fr-CH;q=0.8,en;q=0.7", "Europe/Zurich"),
    "FR": ("fr_FR", "fr", "fr-FR,fr;q=0.9,en;q=0.8", "Europe/Paris"),
    "ES": ("es_ES", "es", "es-ES,es;q=0.9,en;q=0.8", "Europe/Madrid"),
    "IT": ("it_IT", "it", "it-IT,it;q=0.9,en;q=0.8", "Europe/Rome"),
    "PT": ("pt_PT", "pt", "pt-PT,pt;q=0.9,en;q=0.8", "Europe/Lisbon"),
    "BR": ("pt_BR", "pt", "pt-BR,pt;q=0.9,en;q=0.8", "America/Sao_Paulo"),
    "MX": ("es_MX", "es", "es-MX,es;q=0.9,en;q=0.8", "America/Mexico_City"),
    "AR": ("es_AR", "es", "es-AR,es;q=0.9,en;q=0.8", "America/Argentina/Buenos_Aires"),
    "CL": ("es_CL", "es", "es-CL,es;q=0.9,en;q=0.8", "America/Santiago"),
    "CO": ("es_CO", "es", "es-CO,es;q=0.9,en;q=0.8", "America/Bogota"),
    "SE": ("sv_SE", "sv", "sv-SE,sv;q=0.9,en;q=0.8", "Europe/Stockholm"),
    "NO": ("nb_NO", "nb", "nb-NO,nb;q=0.9,en;q=0.8", "Europe/Oslo"),
    "DK": ("da_DK", "da", "da-DK,da;q=0.9,en;q=0.8", "Europe/Copenhagen"),
    "FI": ("fi_FI", "fi", "fi-FI,fi;q=0.9,en;q=0.8", "Europe/Helsinki"),
    "PL": ("pl_PL", "pl", "pl-PL,pl;q=0.9,en;q=0.8", "Europe/Warsaw"),
    "CZ": ("cs_CZ", "cs", "cs-CZ,cs;q=0.9,en;q=0.8", "Europe/Prague"),
    "HU": ("hu_HU", "hu", "hu-HU,hu;q=0.9,en;q=0.8", "Europe/Budapest"),
    "RO": ("ro_RO", "ro", "ro-RO,ro;q=0.9,en;q=0.8", "Europe/Bucharest"),
    "GR": ("el_GR", "el", "el-GR,el;q=0.9,en;q=0.8", "Europe/Athens"),
    "TR": ("tr_TR", "tr", "tr-TR,tr;q=0.9,en;q=0.8", "Europe/Istanbul"),
    "UA": ("uk_UA", "uk", "uk-UA,uk;q=0.9,en;q=0.8", "Europe/Kyiv"),
    "RU": ("ru_RU", "ru", "ru-RU,ru;q=0.9,en;q=0.8", "Europe/Moscow"),
    "JP": ("ja_JP", "ja", "ja-JP,ja;q=0.9,en;q=0.8", "Asia/Tokyo"),
    "KR": ("ko_KR", "ko", "ko-KR,ko;q=0.9,en;q=0.8", "Asia/Seoul"),
    "CN": ("zh_CN", "zh", "zh-CN,zh;q=0.9,en;q=0.8", "Asia/Shanghai"),
    "TW": ("zh_TW", "zh", "zh-TW,zh;q=0.9,en;q=0.8", "Asia/Taipei"),
    "HK": ("zh_HK", "zh", "zh-HK,zh;q=0.9,en;q=0.8", "Asia/Hong_Kong"),
    "SG": ("en_SG", "en", "en-SG,en;q=0.9", "Asia/Singapore"),
    "MY": ("en_MY", "en", "en-MY,en;q=0.9,ms;q=0.5", "Asia/Kuala_Lumpur"),
    "ID": ("id_ID", "id", "id-ID,id;q=0.9,en;q=0.8", "Asia/Jakarta"),
    "TH": ("th_TH", "th", "th-TH,th;q=0.9,en;q=0.8", "Asia/Bangkok"),
    "VN": ("vi_VN", "vi", "vi-VN,vi;q=0.9,en;q=0.8", "Asia/Ho_Chi_Minh"),
    "PH": ("en_PH", "en", "en-PH,en;q=0.9", "Asia/Manila"),
    "IN": ("en_IN", "en", "en-IN,en;q=0.9,hi;q=0.8", "Asia/Kolkata"),
    "BD": ("en_US", "en", "en-US,en;q=0.9,bn;q=0.5", "Asia/Dhaka"),
    "PK": ("en_GB", "en", "en-GB,en;q=0.9,ur;q=0.5", "Asia/Karachi"),
    "AE": ("ar_AE", "ar", "ar-AE,ar;q=0.9,en;q=0.8", "Asia/Dubai"),
    "SA": ("ar_SA", "ar", "ar-SA,ar;q=0.9,en;q=0.8", "Asia/Riyadh"),
    "IL": ("he_IL", "he", "he-IL,he;q=0.9,en;q=0.8", "Asia/Jerusalem"),
    "ZA": ("en_ZA", "en", "en-ZA,en;q=0.9", "Africa/Johannesburg"),
    "NG": ("en_NG", "en", "en-NG,en;q=0.9", "Africa/Lagos"),
    "EG": ("ar_EG", "ar", "ar-EG,ar;q=0.9,en;q=0.8", "Africa/Cairo"),
}

APP_REFERERS = {
    "Facebook": "https://l.facebook.com/",
    "Messenger": "https://l.facebook.com/",
    "Instagram": "https://l.instagram.com/",
    "TikTok": "https://www.tiktok.com/",
    "X": "https://t.co/",
    "Chrome": "https://www.google.com/",
    "Safari": "https://www.google.com/",
}

IOS_18_VARIANTS = ["18_5", "18_6_2", "18_7_1"]
IOS_26_VARIANTS = ["26_0_1", "26_1", "26_2", "26_3"]
IOS_27_VARIANTS = ["27_0", "27_1", "27_2", "27_2_1"]

IPHONE_MODELS = [
    ("iPhone 11", "iPhone12,1", IOS_18_VARIANTS + IOS_26_VARIANTS + IOS_27_VARIANTS),
    ("iPhone 12", "iPhone13,2", IOS_18_VARIANTS + IOS_26_VARIANTS + IOS_27_VARIANTS),
    ("iPhone 13", "iPhone14,5", IOS_18_VARIANTS + IOS_26_VARIANTS + IOS_27_VARIANTS),
    ("iPhone 13 Pro", "iPhone14,2", IOS_18_VARIANTS + IOS_26_VARIANTS + IOS_27_VARIANTS),
    ("iPhone 14", "iPhone14,7", IOS_18_VARIANTS + IOS_26_VARIANTS + IOS_27_VARIANTS),
    ("iPhone 14 Pro Max", "iPhone15,3", IOS_18_VARIANTS + IOS_26_VARIANTS + IOS_27_VARIANTS),
    ("iPhone 15", "iPhone15,4", IOS_18_VARIANTS + IOS_26_VARIANTS + IOS_27_VARIANTS),
    ("iPhone 15 Pro", "iPhone16,1", IOS_18_VARIANTS + IOS_26_VARIANTS + IOS_27_VARIANTS),
    ("iPhone 15 Pro Max", "iPhone16,2", IOS_18_VARIANTS + IOS_26_VARIANTS + IOS_27_VARIANTS),
    ("iPhone 16", "iPhone17,3", IOS_18_VARIANTS + IOS_26_VARIANTS + IOS_27_VARIANTS),
    ("iPhone 16 Pro", "iPhone17,1", IOS_18_VARIANTS + IOS_26_VARIANTS + IOS_27_VARIANTS),
    ("iPhone 16 Pro Max", "iPhone17,2", IOS_18_VARIANTS + IOS_26_VARIANTS + IOS_27_VARIANTS),
    ("iPhone 17", "iPhone18,3", IOS_26_VARIANTS + IOS_27_VARIANTS),
    ("iPhone 17 Pro Max", "iPhone18,2", IOS_26_VARIANTS + IOS_27_VARIANTS),
]

ANDROID_PRIMARY_MODELS = [
    ("Samsung Galaxy S22", "SM-S901U", ["14", "15", "16"]),
    ("Samsung Galaxy S23", "SM-S911U", ["14", "15", "16", "17"]),
    ("Samsung Galaxy S23 Ultra", "SM-S918U", ["14", "15", "16", "17"]),
    ("Samsung Galaxy S24", "SM-S921U", ["14", "15", "16", "17"]),
    ("Samsung Galaxy S24 Ultra", "SM-S928U", ["14", "15", "16", "17"]),
    ("Samsung Galaxy S25", "SM-S931U", ["15", "16", "17"]),
    ("Samsung Galaxy S25 Ultra", "SM-S938U", ["15", "16", "17"]),
    ("Samsung Galaxy A35 5G", "SM-A356U", ["14", "15", "16", "17"]),
    ("Samsung Galaxy A54 5G", "SM-A546U", ["14", "15", "16"]),
    ("Samsung Galaxy A55 5G", "SM-A556B", ["14", "15", "16", "17"]),
    ("Google Pixel 7", "Pixel 7", ["14", "15", "16", "17"]),
    ("Google Pixel 8", "Pixel 8", ["14", "15", "16", "17"]),
    ("Google Pixel 8 Pro", "Pixel 8 Pro", ["14", "15", "16", "17"]),
    ("Google Pixel 9", "Pixel 9", ["14", "15", "16", "17"]),
    ("Google Pixel 9 Pro XL", "Pixel 9 Pro XL", ["14", "15", "16", "17"]),
]

ANDROID_SECONDARY_MODELS = [
    ("Motorola Moto G Power 5G", "moto g power 5G", ["14", "15"]),
    ("Xiaomi 14", "23127PN0CG", ["14", "15", "16"]),
    ("Xiaomi Redmi Note 13 Pro", "2312DRA50G", ["14", "15"]),
    ("OPPO Reno 12", "CPH2625", ["14", "15", "16"]),
    ("OnePlus 12", "CPH2583", ["14", "15", "16", "17"]),
    ("Nothing Phone (2)", "A065", ["14", "15", "16"]),
]

DEVICE_HARDWARE_SPECS = {
    "iPhone 11": (414, 896, 2),
    "iPhone 12": (390, 844, 3),
    "iPhone 13": (390, 844, 3),
    "iPhone 13 Pro": (390, 844, 3),
    "iPhone 14": (390, 844, 3),
    "iPhone 14 Pro Max": (430, 932, 3),
    "iPhone 15": (393, 852, 3),
    "iPhone 15 Pro": (393, 852, 3),
    "iPhone 15 Pro Max": (430, 932, 3),
    "iPhone 16": (393, 852, 3),
    "iPhone 16 Pro": (402, 874, 3),
    "iPhone 16 Pro Max": (430, 932, 3),
    "iPhone 17": (402, 874, 3),
    "iPhone 17 Pro Max": (440, 956, 3),
    "Samsung Galaxy S22": (360, 780, 3),
    "Samsung Galaxy S23": (360, 780, 3),
    "Samsung Galaxy S23 Ultra": (412, 915, 3.5),
    "Samsung Galaxy S24": (360, 780, 3),
    "Samsung Galaxy S24 Ultra": (412, 915, 3.5),
    "Samsung Galaxy S25": (360, 780, 3),
    "Samsung Galaxy S25 Ultra": (412, 915, 3.5),
    "Samsung Galaxy A35 5G": (384, 832, 2.625),
    "Samsung Galaxy A54 5G": (384, 832, 2.625),
    "Samsung Galaxy A55 5G": (384, 832, 2.625),
    "Google Pixel 7": (412, 915, 2.625),
    "Google Pixel 8": (412, 915, 2.625),
    "Google Pixel 8 Pro": (448, 998, 3),
    "Google Pixel 9": (412, 915, 2.625),
    "Google Pixel 9 Pro XL": (448, 998, 3),
    "Motorola Moto G Power 5G": (393, 873, 2.625),
    "Xiaomi 14": (393, 873, 3),
    "Xiaomi Redmi Note 13 Pro": (393, 873, 2.75),
    "OPPO Reno 12": (393, 873, 2.75),
    "OnePlus 12": (412, 915, 3.5),
    "Nothing Phone (2)": (412, 915, 2.625),
}

TIER1_WEST = {"US", "CA", "GB", "AU", "NZ", "IE"}
EUROPE_REGIONS = {"NL", "BE", "DE", "AT", "CH", "FR", "ES", "IT", "PT", "SE", "NO", "DK", "FI", "PL", "CZ", "HU", "RO", "GR", "TR", "UA"}


def load_cached_versions():
    if os.path.isfile(VERSION_CACHE_FILE):
        try:
            with open(VERSION_CACHE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            merged = dict(DEFAULT_VERSIONS)
            for k in DEFAULT_VERSIONS:
                if isinstance(data.get(k), list) and data[k]:
                    merged[k] = data[k][-3:]
            return merged
        except Exception:
            pass
    return dict(DEFAULT_VERSIONS)


def fetch_url_text(url, timeout=5):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def auto_update_versions():
    print(f"{C.YELLOW}{C.BOLD}[ AUTO-UPDATE ]{C.RESET} {C.DIM}Checking app versions...{C.RESET}")
    versions = load_cached_versions()
    updated_count = 0
    try:
        raw = fetch_url_text("https://versionhistory.googleapis.com/v1/chrome/platforms/android/channels/stable/versions")
        data = json.loads(raw)
        vers = [v["version"] for v in data.get("versions", []) if "version" in v]
        if vers:
            latest = list(reversed(vers[:3]))
            if latest != versions["chrome"]:
                versions["chrome"] = latest
                updated_count += 1
    except Exception:
        pass
    app_sources = [
        ("facebook", "https://facebook.en.uptodown.com/android/versions", r"\b(\d{3}\.\d+\.\d+\.\d+\.\d+)\b"),
        ("messenger", "https://facebook-messenger.en.uptodown.com/android/versions", r"\b(\d{3}\.\d+\.\d+\.\d+\.\d+)\b"),
        ("instagram", "https://instagram.en.uptodown.com/android/versions", r"\b(\d{3}\.\d+\.\d+\.\d+\.\d+)\b"),
        ("tiktok", "https://tiktok.en.uptodown.com/android/versions", r"\b(\d{2}\.\d+\.\d+)\b"),
    ]
    for key, url, pattern in app_sources:
        try:
            html_txt = fetch_url_text(url)
            found = []
            for m in re.findall(pattern, html_txt):
                if m not in found:
                    found.append(m)
                if len(found) == 3:
                    break
            if found:
                latest = list(reversed(found))
                if latest != versions[key]:
                    versions[key] = latest
                    updated_count += 1
        except Exception:
            pass
    try:
        with open(VERSION_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(versions, f, indent=2)
    except Exception:
        pass
    tag = f"{C.GREEN}[UPDATED]{C.RESET}" if updated_count > 0 else f"{C.GREEN}[READY]{C.RESET}"
    print(f"  {tag} Chrome {versions['chrome'][-1]} | FB {versions['facebook'][-1]} | IG {versions['instagram'][-1]} | TT {versions['tiktok'][-1]}\n")
    return versions


def build_opener(proxy_url=""):
    if not proxy_url:
        return urllib.request.build_opener(), None
    parsed = urllib.parse.urlsplit(proxy_url)
    clean_proxy = f"{parsed.scheme}://{parsed.hostname}:{parsed.port}" if parsed.port else f"{parsed.scheme}://{parsed.hostname}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": clean_proxy, "https": clean_proxy}))
    proxy_auth = None
    if parsed.username is not None:
        creds = f"{urllib.parse.unquote(parsed.username)}:{urllib.parse.unquote(parsed.password or '')}"
        proxy_auth = "Basic " + base64.b64encode(creds.encode()).decode("ascii")
    return opener, proxy_auth


def _fetch_json_via_proxy(url, proxy_url="", timeout=7):
    headers = {"User-Agent": "Mozilla/5.0"}
    if proxy_url.startswith("socks5"):
        _, _, body = fetch_via_socks5(url, headers, proxy_url, timeout=timeout)
        return json.loads(body.decode("utf-8"))
    opener, proxy_auth = build_opener(proxy_url)
    if proxy_auth:
        headers["Proxy-Authorization"] = proxy_auth
    req = urllib.request.Request(url, headers=headers)
    with opener.open(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def extract_country_from_proxy(proxy_url):
    if not proxy_url:
        return ""
    parsed = urllib.parse.urlsplit(proxy_url)
    user = parsed.username or ""
    host = parsed.hostname or ""
    host_no_tld = ".".join(host.split(".")[:-1]) if "." in host else host
    for text_part in (user, host_no_tld):
        m = re.search(r"(?:region|country|loc|geo)[-_:=]?([A-Za-z]{2})(?:[^A-Za-z]|$)", text_part, re.IGNORECASE)
        if m and m.group(1).upper() in COUNTRY_LOCALES:
            return m.group(1).upper()
        for tok in re.split(r"[-_.:/]+", text_part):
            if len(tok) == 2 and tok.upper() in COUNTRY_LOCALES:
                return tok.upper()
    return ""


def _build_geo_dict(ip, cc, tz=""):
    cc = (cc or "US").upper()
    if cc == "UK":
        cc = "GB"
    locale, short_lang, accept_lang, default_tz = COUNTRY_LOCALES.get(cc, (f"en_{cc}", "en", f"en-{cc},en;q=0.9", "UTC"))
    return {"ip": ip or "Unknown", "country": cc, "locale": locale, "short_lang": short_lang, "accept_lang": accept_lang, "timezone": tz or default_tz}


def detect_ip_geo(proxy_url=""):
    try:
        d = _fetch_json_via_proxy("http://ip-api.com/json/?fields=status,query,countryCode,timezone", proxy_url)
        if d.get("status") == "success" and d.get("countryCode"):
            return _build_geo_dict(d.get("query"), d.get("countryCode"), d.get("timezone"))
    except Exception:
        pass
    try:
        d = _fetch_json_via_proxy("https://ipwho.is/", proxy_url)
        if d.get("success") and d.get("country_code"):
            tz = (d.get("timezone") or {}).get("id", "")
            return _build_geo_dict(d.get("ip"), d.get("country_code"), tz)
    except Exception:
        pass
    try:
        d = _fetch_json_via_proxy("https://ipinfo.io/json", proxy_url)
        if d.get("country"):
            return _build_geo_dict(d.get("ip"), d.get("country"), d.get("timezone"))
    except Exception:
        pass
    hint_cc = extract_country_from_proxy(proxy_url) or "US"
    return _build_geo_dict(mask_proxy(proxy_url) if proxy_url else "Direct", hint_cc)


def pick_android_device(country="US"):
    cc = (country or "US").upper()
    if cc in TIER1_WEST:
        w = [93, 7]
    elif cc in EUROPE_REGIONS:
        w = [70, 30]
    else:
        w = [50, 50]
    pool = random.choices([ANDROID_PRIMARY_MODELS, ANDROID_SECONDARY_MODELS], weights=w, k=1)[0]
    return random.choice(pool)


def localize_samsung_code(device_name, device_code, country):
    if not device_name.startswith("Samsung"):
        return device_code
    cc = (country or "US").upper()
    if cc in ("US", "CA"):
        return device_code[:-1] + "U" if device_code.endswith("B") else device_code
    return device_code[:-1] + "B" if device_code.endswith("U") else device_code


def pick_app_for_region(country, forced_source="auto"):
    src = _normalize_source_choice(forced_source)
    if isinstance(src, list):
        if len(src) == 1:
            return src[0]
        w = [BASE_APP_WEIGHTS.get(a, 10) for a in src]
        return random.choices(src, weights=w, k=1)[0]
    cc = (country or "US").upper()
    if cc in TIER1_WEST:
        w = [38, 7, 27, 14, 9, 3, 2]
    elif cc in EUROPE_REGIONS:
        w = [37, 8, 26, 15, 9, 3, 2]
    else:
        w = [41, 9, 23, 14, 8, 3, 2]
    return random.choices(["Facebook", "Messenger", "Instagram", "TikTok", "X", "Chrome", "Safari"], weights=w, k=1)[0]


def build_app_schedule(total, forced_source="auto"):
    src = _normalize_source_choice(forced_source)
    if isinstance(src, list):
        if len(src) == 1:
            return [src[0] for _ in range(total)]
        total_w = sum(BASE_APP_WEIGHTS.get(a, 10) for a in src)
        sched = []
        for idx, app_name in enumerate(src):
            if idx == len(src) - 1:
                cnt = max(0, total - len(sched))
            else:
                share = BASE_APP_WEIGHTS.get(app_name, 10) / float(total_w)
                cnt = max(1, round(total * share)) if total >= len(src) else round(total * share)
            sched.extend([app_name] * cnt)
        while len(sched) > total:
            sched.pop()
        while len(sched) < total:
            sched.append(random.choice(src))
        random.shuffle(sched)
        return sched

    if total < 5:
        return [pick_app_for_region("US", "auto") for _ in range(total)]
    fb = max(1, round(total * 0.38))
    ig = max(1, round(total * 0.27))
    tt = max(1, round(total * 0.14))
    xw = max(1, round(total * 0.09))
    msg = max(1, round(total * 0.07))
    br = max(0, total - (fb + ig + tt + xw + msg))
    sched = (
        ["Facebook"] * fb
        + ["Instagram"] * ig
        + ["TikTok"] * tt
        + ["X"] * xw
        + ["Messenger"] * msg
        + [random.choice(["Chrome", "Safari"]) for _ in range(br)]
    )
    while len(sched) > total:
        sched.pop()
    while len(sched) < total:
        sched.append("Facebook")
    random.shuffle(sched)
    return sched


# ==============================================================================
# 1. CENTRALIZED DEVICE-PROFILE DATA STRUCTURES (ANDROID, iOS, DESKTOP)
# ==============================================================================

@dataclass(frozen=True)
class DisplayMetrics:
    """Exact CSS viewport, screen, available screen, browser window, and DPR metrics."""
    css_width: int
    css_height: int
    screen_width: int
    screen_height: int
    avail_width: int
    avail_height: int
    device_pixel_ratio: float
    color_depth: int = 24
    pixel_depth: int = 24
    zoom_factor: float = 1.0
    browser_chrome_top: int = 0
    browser_chrome_bottom: int = 0
    browser_chrome_side: int = 0
    status_bar_height: int = 0
    nav_bar_height: int = 0
    orientation_type: str = "portrait-primary"
    orientation_angle: int = 0

    @property
    def outer_width(self) -> int:
        return self.css_width + (self.browser_chrome_side * 2)

    @property
    def outer_height(self) -> int:
        return self.css_height + self.browser_chrome_top + self.browser_chrome_bottom

    @property
    def physical_width(self) -> int:
        return int(round(self.screen_width * self.device_pixel_ratio))

    @property
    def physical_height(self) -> int:
        return int(round(self.screen_height * self.device_pixel_ratio))


@dataclass(frozen=True)
class FontProfileSpec:
    """Typography configuration per platform/vendor family."""
    primary_family: str
    fallback_stack: Tuple[str, ...]
    expected_system_fonts: Tuple[str, ...]
    generic_family: str = "sans-serif"
    default_font_size_px: int = 16
    line_height_ratio: float = 1.2

    @property
    def css_font_family(self) -> str:
        all_fonts = [self.primary_family] + [
            f for f in self.fallback_stack if f.lower() != self.primary_family.lower()
        ]
        formatted = []
        for f in all_fonts:
            if f in ("sans-serif", "serif", "monospace", "system-ui", "-apple-system", "BlinkMacSystemFont"):
                formatted.append(f)
            else:
                formatted.append(f"'{f}'" if " " in f else f)
        if self.generic_family not in formatted:
            formatted.append(self.generic_family)
        return ", ".join(formatted)


@dataclass(frozen=True)
class DeviceProfileSpec:
    """Unified immutable device profile specification."""
    profile_id: str
    category: str  # "android" | "ios" | "desktop"
    device_name: str
    device_code: str
    vendor: str
    os_name: str
    os_versions: Tuple[str, ...]
    platform_navigator: str
    is_mobile: bool
    has_touch: bool
    max_touch_points: int
    hardware_concurrency: int
    device_memory: int
    webgl_vendor: str
    webgl_renderer: str
    display: DisplayMetrics
    typography: FontProfileSpec
    region_tier: str = "global"  # "primary" | "secondary" | "desktop"


# ==============================================================================
# 2. PLATFORM-SPECIFIC PROFILES (ANDROID / iOS / DESKTOP)
# ==============================================================================

IOS_FONT_SPEC = FontProfileSpec(
    primary_family="-apple-system",
    fallback_stack=("SF Pro Text", "SF Pro Display", "Helvetica Neue", "Helvetica", "Arial", "sans-serif"),
    expected_system_fonts=("SF Pro Text", "SF Pro Display", "Helvetica Neue", "Helvetica", "Arial", "Georgia", "Courier New"),
    generic_family="sans-serif",
)

ANDROID_AOSP_FONT_SPEC = FontProfileSpec(
    primary_family="Roboto",
    fallback_stack=("Noto Sans", "Droid Sans", "Arial", "sans-serif"),
    expected_system_fonts=("Roboto", "Noto Sans", "Noto Color Emoji", "Droid Sans", "Droid Serif", "Droid Sans Mono"),
    generic_family="sans-serif",
)

SAMSUNG_ONEUI_FONT_SPEC = FontProfileSpec(
    primary_family="SamsungOne",
    fallback_stack=("Roboto", "Noto Sans", "Droid Sans", "sans-serif"),
    expected_system_fonts=("SamsungOne", "Roboto", "Noto Sans", "Noto Color Emoji", "Droid Sans"),
    generic_family="sans-serif",
)

WINDOWS_DESKTOP_FONT_SPEC = FontProfileSpec(
    primary_family="Segoe UI",
    fallback_stack=("system-ui", "Arial", "Helvetica Neue", "sans-serif"),
    expected_system_fonts=("Segoe UI", "Arial", "Calibri", "Cambria", "Consolas", "Times New Roman", "Verdana"),
    generic_family="sans-serif",
)

MACOS_DESKTOP_FONT_SPEC = FontProfileSpec(
    primary_family="-apple-system",
    fallback_stack=("BlinkMacSystemFont", "SF Pro Text", "Helvetica Neue", "Helvetica", "Arial", "sans-serif"),
    expected_system_fonts=("SF Pro Text", "Helvetica Neue", "Helvetica", "Arial", "Menlo", "Times", "Courier"),
    generic_family="sans-serif",
)

LINUX_DESKTOP_FONT_SPEC = FontProfileSpec(
    primary_family="Ubuntu",
    fallback_stack=("Noto Sans", "Liberation Sans", "DejaVu Sans", "Arial", "sans-serif"),
    expected_system_fonts=("DejaVu Sans", "Liberation Sans", "Noto Sans", "Ubuntu", "FreeSans"),
    generic_family="sans-serif",
)


def _ios_display(css_w: int, css_h: int, dpr: float, status_bar: int = 47, nav_bar: int = 34, url_bar: int = 50) -> DisplayMetrics:
    # iOS Safari: screen.width/height equal full CSS device screen; availHeight excludes status bar;
    # CSS viewport height excludes status bar + Safari top/bottom chrome.
    screen_w = css_w
    screen_h = css_h + status_bar + nav_bar + url_bar
    avail_w = screen_w
    avail_h = screen_h - status_bar
    return DisplayMetrics(
        css_width=css_w,
        css_height=css_h,
        screen_width=screen_w,
        screen_height=screen_h,
        avail_width=avail_w,
        avail_height=avail_h,
        device_pixel_ratio=dpr,
        color_depth=24,
        pixel_depth=24,
        zoom_factor=1.0,
        browser_chrome_top=status_bar + url_bar,
        browser_chrome_bottom=nav_bar,
        browser_chrome_side=0,
        status_bar_height=status_bar,
        nav_bar_height=nav_bar,
        orientation_type="portrait-primary",
        orientation_angle=0,
    )


def _android_display(css_w: int, css_h: int, dpr: float, status_bar: int = 28, nav_bar: int = 48, url_bar: int = 56) -> DisplayMetrics:
    # Android Chrome / WebView: screen reflects full logical screen, availHeight excludes system status + gesture/nav bar,
    # CSS viewport excludes status bar + browser address bar + navigation bar.
    screen_w = css_w
    screen_h = css_h + status_bar + url_bar + nav_bar
    avail_w = screen_w
    avail_h = screen_h - status_bar - nav_bar
    return DisplayMetrics(
        css_width=css_w,
        css_height=css_h,
        screen_width=screen_w,
        screen_height=screen_h,
        avail_width=avail_w,
        avail_height=avail_h,
        device_pixel_ratio=dpr,
        color_depth=24,
        pixel_depth=24,
        zoom_factor=1.0,
        browser_chrome_top=status_bar + url_bar,
        browser_chrome_bottom=nav_bar,
        browser_chrome_side=0,
        status_bar_height=status_bar,
        nav_bar_height=nav_bar,
        orientation_type="portrait-primary",
        orientation_angle=0,
    )


def _desktop_display(
    screen_w: int,
    screen_h: int,
    dpr: float = 1.0,
    taskbar_h: int = 40,
    chrome_top: int = 88,
    chrome_side: int = 0,
    maximized: bool = True,
    zoom_factor: float = 1.0,
) -> DisplayMetrics:
    avail_w = screen_w
    avail_h = max(480, screen_h - taskbar_h)
    win_w = avail_w if maximized else int(round(avail_w * 0.85))
    win_h = avail_h if maximized else int(round(avail_h * 0.88))
    css_w = max(320, int(round((win_w - chrome_side * 2) / zoom_factor)))
    css_h = max(240, int(round((win_h - chrome_top) / zoom_factor)))
    return DisplayMetrics(
        css_width=css_w,
        css_height=css_h,
        screen_width=screen_w,
        screen_height=screen_h,
        avail_width=avail_w,
        avail_height=avail_h,
        device_pixel_ratio=dpr,
        color_depth=24,
        pixel_depth=24,
        zoom_factor=zoom_factor,
        browser_chrome_top=chrome_top,
        browser_chrome_bottom=0,
        browser_chrome_side=chrome_side,
        status_bar_height=0,
        nav_bar_height=taskbar_h,
        orientation_type="landscape-primary",
        orientation_angle=0,
    )


IOS_PROFILES: Dict[str, DeviceProfileSpec] = {
    "iPhone 11": DeviceProfileSpec(
        profile_id="ios_iphone_11", category="ios", device_name="iPhone 11", device_code="iPhone12,1",
        vendor="Apple", os_name="iOS", os_versions=("18_5", "18_6_2", "18_7_1", "26_0_1", "26_1"),
        platform_navigator="iPhone", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=6, device_memory=4, webgl_vendor="Apple Inc.", webgl_renderer="Apple GPU",
        display=_ios_display(414, 765, 2.0, status_bar=48, nav_bar=34, url_bar=49),
        typography=IOS_FONT_SPEC, region_tier="primary",
    ),
    "iPhone 12": DeviceProfileSpec(
        profile_id="ios_iphone_12", category="ios", device_name="iPhone 12", device_code="iPhone13,2",
        vendor="Apple", os_name="iOS", os_versions=("18_5", "18_6_2", "18_7_1", "26_0_1", "26_2"),
        platform_navigator="iPhone", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=6, device_memory=4, webgl_vendor="Apple Inc.", webgl_renderer="Apple GPU",
        display=_ios_display(390, 713, 3.0, status_bar=47, nav_bar=34, url_bar=50),
        typography=IOS_FONT_SPEC, region_tier="primary",
    ),
    "iPhone 13": DeviceProfileSpec(
        profile_id="ios_iphone_13", category="ios", device_name="iPhone 13", device_code="iPhone14,5",
        vendor="Apple", os_name="iOS", os_versions=("18_5", "18_6_2", "18_7_1", "26_1", "26_3"),
        platform_navigator="iPhone", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=6, device_memory=4, webgl_vendor="Apple Inc.", webgl_renderer="Apple GPU",
        display=_ios_display(390, 713, 3.0, status_bar=47, nav_bar=34, url_bar=50),
        typography=IOS_FONT_SPEC, region_tier="primary",
    ),
    "iPhone 13 Pro": DeviceProfileSpec(
        profile_id="ios_iphone_13_pro", category="ios", device_name="iPhone 13 Pro", device_code="iPhone14,2",
        vendor="Apple", os_name="iOS", os_versions=("18_5", "18_6_2", "18_7_1", "26_1", "26_3"),
        platform_navigator="iPhone", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=6, device_memory=6, webgl_vendor="Apple Inc.", webgl_renderer="Apple GPU",
        display=_ios_display(390, 713, 3.0, status_bar=47, nav_bar=34, url_bar=50),
        typography=IOS_FONT_SPEC, region_tier="primary",
    ),
    "iPhone 14": DeviceProfileSpec(
        profile_id="ios_iphone_14", category="ios", device_name="iPhone 14", device_code="iPhone14,7",
        vendor="Apple", os_name="iOS", os_versions=("18_5", "18_6_2", "18_7_1", "26_1", "26_3"),
        platform_navigator="iPhone", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=6, device_memory=6, webgl_vendor="Apple Inc.", webgl_renderer="Apple GPU",
        display=_ios_display(390, 713, 3.0, status_bar=47, nav_bar=34, url_bar=50),
        typography=IOS_FONT_SPEC, region_tier="primary",
    ),
    "iPhone 14 Pro Max": DeviceProfileSpec(
        profile_id="ios_iphone_14_pro_max", category="ios", device_name="iPhone 14 Pro Max", device_code="iPhone15,3",
        vendor="Apple", os_name="iOS", os_versions=("18_5", "18_6_2", "18_7_1", "26_2", "26_3"),
        platform_navigator="iPhone", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=6, device_memory=6, webgl_vendor="Apple Inc.", webgl_renderer="Apple GPU",
        display=_ios_display(430, 789, 3.0, status_bar=59, nav_bar=34, url_bar=50),
        typography=IOS_FONT_SPEC, region_tier="primary",
    ),
    "iPhone 15": DeviceProfileSpec(
        profile_id="ios_iphone_15", category="ios", device_name="iPhone 15", device_code="iPhone15,4",
        vendor="Apple", os_name="iOS", os_versions=("18_5", "18_6_2", "18_7_1", "26_2", "26_3"),
        platform_navigator="iPhone", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=6, device_memory=6, webgl_vendor="Apple Inc.", webgl_renderer="Apple GPU",
        display=_ios_display(393, 709, 3.0, status_bar=59, nav_bar=34, url_bar=50),
        typography=IOS_FONT_SPEC, region_tier="primary",
    ),
    "iPhone 15 Pro": DeviceProfileSpec(
        profile_id="ios_iphone_15_pro", category="ios", device_name="iPhone 15 Pro", device_code="iPhone16,1",
        vendor="Apple", os_name="iOS", os_versions=("18_5", "18_6_2", "18_7_1", "26_2", "26_3"),
        platform_navigator="iPhone", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=6, device_memory=8, webgl_vendor="Apple Inc.", webgl_renderer="Apple GPU",
        display=_ios_display(393, 709, 3.0, status_bar=59, nav_bar=34, url_bar=50),
        typography=IOS_FONT_SPEC, region_tier="primary",
    ),
    "iPhone 15 Pro Max": DeviceProfileSpec(
        profile_id="ios_iphone_15_pro_max", category="ios", device_name="iPhone 15 Pro Max", device_code="iPhone16,2",
        vendor="Apple", os_name="iOS", os_versions=("18_5", "18_6_2", "18_7_1", "26_2", "26_3"),
        platform_navigator="iPhone", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=6, device_memory=8, webgl_vendor="Apple Inc.", webgl_renderer="Apple GPU",
        display=_ios_display(430, 789, 3.0, status_bar=59, nav_bar=34, url_bar=50),
        typography=IOS_FONT_SPEC, region_tier="primary",
    ),
    "iPhone 16": DeviceProfileSpec(
        profile_id="ios_iphone_16", category="ios", device_name="iPhone 16", device_code="iPhone17,3",
        vendor="Apple", os_name="iOS", os_versions=("18_6_2", "18_7_1", "26_1", "26_2", "26_3"),
        platform_navigator="iPhone", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=6, device_memory=8, webgl_vendor="Apple Inc.", webgl_renderer="Apple GPU",
        display=_ios_display(393, 709, 3.0, status_bar=59, nav_bar=34, url_bar=50),
        typography=IOS_FONT_SPEC, region_tier="primary",
    ),
    "iPhone 16 Pro": DeviceProfileSpec(
        profile_id="ios_iphone_16_pro", category="ios", device_name="iPhone 16 Pro", device_code="iPhone17,1",
        vendor="Apple", os_name="iOS", os_versions=("18_6_2", "18_7_1", "26_1", "26_2", "26_3"),
        platform_navigator="iPhone", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=6, device_memory=8, webgl_vendor="Apple Inc.", webgl_renderer="Apple GPU",
        display=_ios_display(402, 728, 3.0, status_bar=62, nav_bar=34, url_bar=50),
        typography=IOS_FONT_SPEC, region_tier="primary",
    ),
    "iPhone 16 Pro Max": DeviceProfileSpec(
        profile_id="ios_iphone_16_pro_max", category="ios", device_name="iPhone 16 Pro Max", device_code="iPhone17,2",
        vendor="Apple", os_name="iOS", os_versions=("18_6_2", "18_7_1", "26_1", "26_2", "26_3"),
        platform_navigator="iPhone", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=6, device_memory=8, webgl_vendor="Apple Inc.", webgl_renderer="Apple GPU",
        display=_ios_display(440, 810, 3.0, status_bar=62, nav_bar=34, url_bar=50),
        typography=IOS_FONT_SPEC, region_tier="primary",
    ),
    "iPhone 17": DeviceProfileSpec(
        profile_id="ios_iphone_17", category="ios", device_name="iPhone 17", device_code="iPhone18,3",
        vendor="Apple", os_name="iOS", os_versions=("26_0_1", "26_1", "26_2", "26_3"),
        platform_navigator="iPhone", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=6, device_memory=8, webgl_vendor="Apple Inc.", webgl_renderer="Apple GPU",
        display=_ios_display(402, 728, 3.0, status_bar=62, nav_bar=34, url_bar=50),
        typography=IOS_FONT_SPEC, region_tier="primary",
    ),
    "iPhone 17 Pro Max": DeviceProfileSpec(
        profile_id="ios_iphone_17_pro_max", category="ios", device_name="iPhone 17 Pro Max", device_code="iPhone18,2",
        vendor="Apple", os_name="iOS", os_versions=("26_0_1", "26_1", "26_2", "26_3"),
        platform_navigator="iPhone", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=6, device_memory=8, webgl_vendor="Apple Inc.", webgl_renderer="Apple GPU",
        display=_ios_display(440, 810, 3.0, status_bar=62, nav_bar=34, url_bar=50),
        typography=IOS_FONT_SPEC, region_tier="primary",
    ),
}


ANDROID_PROFILES: Dict[str, DeviceProfileSpec] = {
    "Samsung Galaxy S22": DeviceProfileSpec(
        profile_id="and_samsung_s22", category="android", device_name="Samsung Galaxy S22", device_code="SM-S901U",
        vendor="Samsung", os_name="Android", os_versions=("14", "15", "16"),
        platform_navigator="Linux armv8l", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=8, device_memory=8, webgl_vendor="Qualcomm", webgl_renderer="Adreno (TM) 730",
        display=_android_display(360, 648, 3.0, status_bar=28, nav_bar=48, url_bar=56),
        typography=SAMSUNG_ONEUI_FONT_SPEC, region_tier="primary",
    ),
    "Samsung Galaxy S23": DeviceProfileSpec(
        profile_id="and_samsung_s23", category="android", device_name="Samsung Galaxy S23", device_code="SM-S911U",
        vendor="Samsung", os_name="Android", os_versions=("14", "15", "16", "17"),
        platform_navigator="Linux armv8l", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=8, device_memory=8, webgl_vendor="Qualcomm", webgl_renderer="Adreno (TM) 740",
        display=_android_display(360, 648, 3.0, status_bar=28, nav_bar=48, url_bar=56),
        typography=SAMSUNG_ONEUI_FONT_SPEC, region_tier="primary",
    ),
    "Samsung Galaxy S23 Ultra": DeviceProfileSpec(
        profile_id="and_samsung_s23_ultra", category="android", device_name="Samsung Galaxy S23 Ultra", device_code="SM-S918U",
        vendor="Samsung", os_name="Android", os_versions=("14", "15", "16", "17"),
        platform_navigator="Linux armv8l", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=8, device_memory=8, webgl_vendor="Qualcomm", webgl_renderer="Adreno (TM) 740",
        display=_android_display(412, 783, 3.5, status_bar=28, nav_bar=48, url_bar=56),
        typography=SAMSUNG_ONEUI_FONT_SPEC, region_tier="primary",
    ),
    "Samsung Galaxy S24": DeviceProfileSpec(
        profile_id="and_samsung_s24", category="android", device_name="Samsung Galaxy S24", device_code="SM-S921U",
        vendor="Samsung", os_name="Android", os_versions=("14", "15", "16", "17"),
        platform_navigator="Linux armv8l", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=8, device_memory=8, webgl_vendor="Qualcomm", webgl_renderer="Adreno (TM) 750",
        display=_android_display(360, 648, 3.0, status_bar=28, nav_bar=48, url_bar=56),
        typography=SAMSUNG_ONEUI_FONT_SPEC, region_tier="primary",
    ),
    "Samsung Galaxy S24 Ultra": DeviceProfileSpec(
        profile_id="and_samsung_s24_ultra", category="android", device_name="Samsung Galaxy S24 Ultra", device_code="SM-S928U",
        vendor="Samsung", os_name="Android", os_versions=("14", "15", "16", "17"),
        platform_navigator="Linux armv8l", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=8, device_memory=8, webgl_vendor="Qualcomm", webgl_renderer="Adreno (TM) 750",
        display=_android_display(412, 783, 3.5, status_bar=28, nav_bar=48, url_bar=56),
        typography=SAMSUNG_ONEUI_FONT_SPEC, region_tier="primary",
    ),
    "Samsung Galaxy S25": DeviceProfileSpec(
        profile_id="and_samsung_s25", category="android", device_name="Samsung Galaxy S25", device_code="SM-S931U",
        vendor="Samsung", os_name="Android", os_versions=("15", "16", "17"),
        platform_navigator="Linux armv8l", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=8, device_memory=8, webgl_vendor="Qualcomm", webgl_renderer="Adreno (TM) 830",
        display=_android_display(360, 648, 3.0, status_bar=28, nav_bar=48, url_bar=56),
        typography=SAMSUNG_ONEUI_FONT_SPEC, region_tier="primary",
    ),
    "Samsung Galaxy S25 Ultra": DeviceProfileSpec(
        profile_id="and_samsung_s25_ultra", category="android", device_name="Samsung Galaxy S25 Ultra", device_code="SM-S938U",
        vendor="Samsung", os_name="Android", os_versions=("15", "16", "17"),
        platform_navigator="Linux armv8l", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=8, device_memory=8, webgl_vendor="Qualcomm", webgl_renderer="Adreno (TM) 830",
        display=_android_display(412, 783, 3.5, status_bar=28, nav_bar=48, url_bar=56),
        typography=SAMSUNG_ONEUI_FONT_SPEC, region_tier="primary",
    ),
    "Samsung Galaxy A35 5G": DeviceProfileSpec(
        profile_id="and_samsung_a35", category="android", device_name="Samsung Galaxy A35 5G", device_code="SM-A356U",
        vendor="Samsung", os_name="Android", os_versions=("14", "15", "16", "17"),
        platform_navigator="Linux armv8l", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=8, device_memory=6, webgl_vendor="ARM", webgl_renderer="Mali-G68 MP5",
        display=_android_display(384, 700, 2.8125, status_bar=28, nav_bar=48, url_bar=56),
        typography=SAMSUNG_ONEUI_FONT_SPEC, region_tier="primary",
    ),
    "Samsung Galaxy A54 5G": DeviceProfileSpec(
        profile_id="and_samsung_a54", category="android", device_name="Samsung Galaxy A54 5G", device_code="SM-A546U",
        vendor="Samsung", os_name="Android", os_versions=("14", "15", "16"),
        platform_navigator="Linux armv8l", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=8, device_memory=6, webgl_vendor="ARM", webgl_renderer="Mali-G68 MP5",
        display=_android_display(384, 700, 2.8125, status_bar=28, nav_bar=48, url_bar=56),
        typography=SAMSUNG_ONEUI_FONT_SPEC, region_tier="primary",
    ),
    "Samsung Galaxy A55 5G": DeviceProfileSpec(
        profile_id="and_samsung_a55", category="android", device_name="Samsung Galaxy A55 5G", device_code="SM-A556B",
        vendor="Samsung", os_name="Android", os_versions=("14", "15", "16", "17"),
        platform_navigator="Linux armv8l", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=8, device_memory=8, webgl_vendor="ARM", webgl_renderer="Xclipse 530",
        display=_android_display(384, 700, 2.8125, status_bar=28, nav_bar=48, url_bar=56),
        typography=SAMSUNG_ONEUI_FONT_SPEC, region_tier="primary",
    ),
    "Google Pixel 7": DeviceProfileSpec(
        profile_id="and_pixel_7", category="android", device_name="Google Pixel 7", device_code="Pixel 7",
        vendor="Google", os_name="Android", os_versions=("14", "15", "16", "17"),
        platform_navigator="Linux armv8l", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=8, device_memory=8, webgl_vendor="ARM", webgl_renderer="Mali-G710",
        display=_android_display(412, 783, 2.625, status_bar=28, nav_bar=48, url_bar=56),
        typography=ANDROID_AOSP_FONT_SPEC, region_tier="primary",
    ),
    "Google Pixel 8": DeviceProfileSpec(
        profile_id="and_pixel_8", category="android", device_name="Google Pixel 8", device_code="Pixel 8",
        vendor="Google", os_name="Android", os_versions=("14", "15", "16", "17"),
        platform_navigator="Linux armv8l", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=8, device_memory=8, webgl_vendor="ARM", webgl_renderer="Mali-G715",
        display=_android_display(412, 783, 2.625, status_bar=28, nav_bar=48, url_bar=56),
        typography=ANDROID_AOSP_FONT_SPEC, region_tier="primary",
    ),
    "Google Pixel 8 Pro": DeviceProfileSpec(
        profile_id="and_pixel_8_pro", category="android", device_name="Google Pixel 8 Pro", device_code="Pixel 8 Pro",
        vendor="Google", os_name="Android", os_versions=("14", "15", "16", "17"),
        platform_navigator="Linux armv8l", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=8, device_memory=8, webgl_vendor="ARM", webgl_renderer="Mali-G715",
        display=_android_display(448, 866, 3.0, status_bar=28, nav_bar=48, url_bar=56),
        typography=ANDROID_AOSP_FONT_SPEC, region_tier="primary",
    ),
    "Google Pixel 9": DeviceProfileSpec(
        profile_id="and_pixel_9", category="android", device_name="Google Pixel 9", device_code="Pixel 9",
        vendor="Google", os_name="Android", os_versions=("14", "15", "16", "17"),
        platform_navigator="Linux armv8l", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=8, device_memory=8, webgl_vendor="ARM", webgl_renderer="Mali-G715",
        display=_android_display(412, 783, 2.625, status_bar=28, nav_bar=48, url_bar=56),
        typography=ANDROID_AOSP_FONT_SPEC, region_tier="primary",
    ),
    "Google Pixel 9 Pro XL": DeviceProfileSpec(
        profile_id="and_pixel_9_pro_xl", category="android", device_name="Google Pixel 9 Pro XL", device_code="Pixel 9 Pro XL",
        vendor="Google", os_name="Android", os_versions=("14", "15", "16", "17"),
        platform_navigator="Linux armv8l", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=8, device_memory=8, webgl_vendor="ARM", webgl_renderer="Mali-G715",
        display=_android_display(448, 866, 3.0, status_bar=28, nav_bar=48, url_bar=56),
        typography=ANDROID_AOSP_FONT_SPEC, region_tier="primary",
    ),
    "Motorola Moto G Power 5G": DeviceProfileSpec(
        profile_id="and_moto_g_power", category="android", device_name="Motorola Moto G Power 5G", device_code="moto g power 5G",
        vendor="Motorola", os_name="Android", os_versions=("14", "15"),
        platform_navigator="Linux armv8l", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=8, device_memory=8, webgl_vendor="Qualcomm", webgl_renderer="Adreno (TM) 619",
        display=_android_display(393, 741, 2.75, status_bar=28, nav_bar=48, url_bar=56),
        typography=ANDROID_AOSP_FONT_SPEC, region_tier="secondary",
    ),
    "Xiaomi 14": DeviceProfileSpec(
        profile_id="and_xiaomi_14", category="android", device_name="Xiaomi 14", device_code="23127PN0CG",
        vendor="Xiaomi", os_name="Android", os_versions=("14", "15", "16"),
        platform_navigator="Linux armv8l", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=8, device_memory=8, webgl_vendor="Qualcomm", webgl_renderer="Adreno (TM) 750",
        display=_android_display(393, 741, 3.0, status_bar=28, nav_bar=48, url_bar=56),
        typography=ANDROID_AOSP_FONT_SPEC, region_tier="secondary",
    ),
    "Xiaomi Redmi Note 13 Pro": DeviceProfileSpec(
        profile_id="and_redmi_note_13_pro", category="android", device_name="Xiaomi Redmi Note 13 Pro", device_code="2312DRA50G",
        vendor="Xiaomi", os_name="Android", os_versions=("14", "15"),
        platform_navigator="Linux armv8l", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=8, device_memory=8, webgl_vendor="Qualcomm", webgl_renderer="Adreno (TM) 710",
        display=_android_display(393, 741, 2.75, status_bar=28, nav_bar=48, url_bar=56),
        typography=ANDROID_AOSP_FONT_SPEC, region_tier="secondary",
    ),
    "OPPO Reno 12": DeviceProfileSpec(
        profile_id="and_oppo_reno_12", category="android", device_name="OPPO Reno 12", device_code="CPH2625",
        vendor="OPPO", os_name="Android", os_versions=("14", "15", "16"),
        platform_navigator="Linux armv8l", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=8, device_memory=8, webgl_vendor="ARM", webgl_renderer="Mali-G615",
        display=_android_display(393, 741, 2.75, status_bar=28, nav_bar=48, url_bar=56),
        typography=ANDROID_AOSP_FONT_SPEC, region_tier="secondary",
    ),
    "OnePlus 12": DeviceProfileSpec(
        profile_id="and_oneplus_12", category="android", device_name="OnePlus 12", device_code="CPH2583",
        vendor="OnePlus", os_name="Android", os_versions=("14", "15", "16", "17"),
        platform_navigator="Linux armv8l", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=8, device_memory=8, webgl_vendor="Qualcomm", webgl_renderer="Adreno (TM) 750",
        display=_android_display(412, 783, 3.5, status_bar=28, nav_bar=48, url_bar=56),
        typography=ANDROID_AOSP_FONT_SPEC, region_tier="secondary",
    ),
    "Nothing Phone (2)": DeviceProfileSpec(
        profile_id="and_nothing_phone_2", category="android", device_name="Nothing Phone (2)", device_code="A065",
        vendor="Nothing", os_name="Android", os_versions=("14", "15", "16"),
        platform_navigator="Linux armv8l", is_mobile=True, has_touch=True, max_touch_points=5,
        hardware_concurrency=8, device_memory=8, webgl_vendor="Qualcomm", webgl_renderer="Adreno (TM) 730",
        display=_android_display(412, 783, 2.625, status_bar=28, nav_bar=48, url_bar=56),
        typography=ANDROID_AOSP_FONT_SPEC, region_tier="secondary",
    ),
}


DESKTOP_PROFILES: Dict[str, DeviceProfileSpec] = {
    "Windows 11 Desktop 1080p": DeviceProfileSpec(
        profile_id="desk_win11_1080p", category="desktop", device_name="Windows 11 Desktop 1080p", device_code="Win64-x64",
        vendor="Microsoft", os_name="Windows", os_versions=("10.0", "11.0"),
        platform_navigator="Win32", is_mobile=False, has_touch=False, max_touch_points=0,
        hardware_concurrency=8, device_memory=8, webgl_vendor="Google Inc. (NVIDIA)", webgl_renderer="ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 Direct3D11 vs_5_0 ps_5_0)",
        display=_desktop_display(1920, 1080, dpr=1.0, taskbar_h=48, chrome_top=88, maximized=True),
        typography=WINDOWS_DESKTOP_FONT_SPEC, region_tier="desktop",
    ),
    "Windows 11 Laptop 125% HiDPI": DeviceProfileSpec(
        profile_id="desk_win11_125dpi", category="desktop", device_name="Windows 11 Laptop 125% HiDPI", device_code="Win64-HiDPI",
        vendor="Microsoft", os_name="Windows", os_versions=("10.0", "11.0"),
        platform_navigator="Win32", is_mobile=False, has_touch=False, max_touch_points=0,
        hardware_concurrency=8, device_memory=8, webgl_vendor="Google Inc. (Intel)", webgl_renderer="ANGLE (Intel, Intel(R) Iris(R) Xe Graphics Direct3D11 vs_5_0 ps_5_0)",
        display=_desktop_display(1536, 864, dpr=1.25, taskbar_h=48, chrome_top=88, maximized=True),
        typography=WINDOWS_DESKTOP_FONT_SPEC, region_tier="desktop",
    ),
    "macOS Sonoma Retina 14": DeviceProfileSpec(
        profile_id="desk_macos_retina14", category="desktop", device_name="macOS Sonoma Retina 14", device_code="MacBookPro18,3",
        vendor="Apple", os_name="macOS", os_versions=("14_6", "15_1"),
        platform_navigator="MacIntel", is_mobile=False, has_touch=False, max_touch_points=0,
        hardware_concurrency=8, device_memory=8, webgl_vendor="Apple Inc.", webgl_renderer="Apple M1 Pro",
        display=_desktop_display(1512, 982, dpr=2.0, taskbar_h=64, chrome_top=84, maximized=True),
        typography=MACOS_DESKTOP_FONT_SPEC, region_tier="desktop",
    ),
    "Linux Desktop 1080p": DeviceProfileSpec(
        profile_id="desk_linux_1080p", category="desktop", device_name="Linux Desktop 1080p", device_code="X11-x86_64",
        vendor="Linux", os_name="Linux", os_versions=("x86_64",),
        platform_navigator="Linux x86_64", is_mobile=False, has_touch=False, max_touch_points=0,
        hardware_concurrency=8, device_memory=8, webgl_vendor="Mesa", webgl_renderer="Mesa Intel(R) UHD Graphics 630",
        display=_desktop_display(1920, 1080, dpr=1.0, taskbar_h=36, chrome_top=86, maximized=True),
        typography=LINUX_DESKTOP_FONT_SPEC, region_tier="desktop",
    ),
}


ALL_DEVICE_PROFILES: Dict[str, DeviceProfileSpec] = {
    **IOS_PROFILES,
    **ANDROID_PROFILES,
    **DESKTOP_PROFILES,
}


# ==============================================================================
# 3. RESOLUTION & DISPLAY CONSISTENCY VALIDATOR
# ==============================================================================

def validate_device_profile(profile: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validates a resolved device profile dictionary for contradictory or unrealistic
    screen, viewport, available screen, window outer dimensions, zoom, and DPR combinations.

    Returns:
      {
        "valid": bool,
        "errors": List[str],
        "warnings": List[str],
        "summary": str,
      }
    """
    errors: List[str] = []
    warnings: List[str] = []

    category = str(profile.get("category") or ("ios" if profile.get("is_ios") else "android")).lower()
    is_mobile = bool(profile.get("is_mobile", category in ("android", "ios")))
    has_touch = bool(profile.get("has_touch", is_mobile))
    max_touch = int(profile.get("max_touch_points", 5 if is_mobile else 0))

    vw = int(profile.get("viewport_width", 0))
    vh = int(profile.get("viewport_height", 0))
    sw = int(profile.get("screen_width", vw))
    sh = int(profile.get("screen_height", vh))
    aw = int(profile.get("avail_width", sw))
    ah = int(profile.get("avail_height", sh))
    ow = int(profile.get("outer_width", vw))
    oh = int(profile.get("outer_height", vh))
    dpr = float(profile.get("device_scale_factor", 1.0))
    zoom = float(profile.get("zoom_factor", 1.0))

    # 1. Basic positive bounds
    for label, val in (("viewport_width", vw), ("viewport_height", vh), ("screen_width", sw), ("screen_height", sh), ("avail_width", aw), ("avail_height", ah)):
        if val <= 0:
            errors.append(f"{label} must be > 0 (got {val})")

    if dpr <= 0 or dpr > 6.0:
        errors.append(f"device_scale_factor out of realistic range (0, 6.0]: got {dpr}")

    if zoom <= 0.25 or zoom > 4.0:
        errors.append(f"zoom_factor out of realistic range (0.25, 4.0]: got {zoom}")

    # 2. Screen vs Available Screen consistency
    if aw > sw:
        errors.append(f"avail_width ({aw}) cannot exceed screen_width ({sw})")
    if ah > sh:
        errors.append(f"avail_height ({ah}) cannot exceed screen_height ({sh})")

    # 3. Viewport vs Available Screen (accounting for zoom)
    eff_win_w = int(round(vw * zoom))
    eff_win_h = int(round(vh * zoom))
    if eff_win_w > sw:
        errors.append(f"Zoomed viewport width ({eff_win_w}px) exceeds screen_width ({sw}px)")
    if eff_win_h > sh:
        errors.append(f"Zoomed viewport height ({eff_win_h}px) exceeds screen_height ({sh}px)")
    if ah > 0 and eff_win_h > ah:
        warnings.append(f"Zoomed viewport height ({eff_win_h}px) exceeds avail_height ({ah}px); OS bar overlap")

    # 4. Outer window dimensions vs inner viewport
    if ow < vw:
        errors.append(f"outer_width ({ow}) cannot be smaller than CSS viewport_width ({vw})")
    if oh < vh:
        errors.append(f"outer_height ({oh}) cannot be smaller than CSS viewport_height ({vh})")

    # 5. Category-specific realism checks
    if category == "ios":
        if not is_mobile or not has_touch or max_touch < 1:
            errors.append("iOS profile must have is_mobile=True, has_touch=True, max_touch_points>=1")
        if dpr not in (2.0, 3.0):
            warnings.append(f"Unusual iOS DPR ({dpr}); real iPhones use 2.0 or 3.0")
        if vw > 460 or vh > 1000 or vw < 320:
            warnings.append(f"Unusual iPhone CSS viewport ({vw}x{vh})")
        if sh <= vh:
            warnings.append(f"iOS screen_height ({sh}) equals/smaller than CSS viewport_height ({vh}); missing Safari/status chrome delta")

    elif category == "android":
        if not is_mobile or not has_touch or max_touch < 1:
            errors.append("Android mobile profile must have is_mobile=True, has_touch=True, max_touch_points>=1")
        if dpr < 1.5 or dpr > 4.5:
            warnings.append(f"Unusual Android DPR ({dpr}); typical range is 1.75–4.0")
        if vw > 520 or vh > 1100 or vw < 320:
            warnings.append(f"Unusual Android phone CSS viewport ({vw}x{vh})")
        if sh <= vh:
            warnings.append(f"Android screen_height ({sh}) equals/smaller than CSS viewport_height ({vh}); missing status/nav chrome delta")

    elif category == "desktop":
        if is_mobile:
            errors.append("Desktop profile cannot set is_mobile=True")
        if vw < 800 or vh < 500:
            warnings.append(f"Desktop CSS viewport ({vw}x{vh}) is unusually narrow/short")
        if dpr not in (1.0, 1.25, 1.5, 1.75, 2.0, 2.5):
            warnings.append(f"Unusual desktop DPR ({dpr})")

    valid = len(errors) == 0
    if valid and not warnings:
        summary = f"PASS ({category.upper()} {vw}x{vh}@{dpr}x, screen {sw}x{sh}, avail {aw}x{ah})"
    elif valid:
        summary = f"PASS_WITH_WARNINGS ({len(warnings)} warn): {warnings[0]}"
    else:
        summary = f"FAIL ({len(errors)} err): {errors[0]}"

    return {
        "valid": valid,
        "errors": errors,
        "warnings": warnings,
        "summary": summary,
    }


# ==============================================================================
# 4. HOST OS FONT DETECTION & PROFILE FONT CONSISTENCY (NO FAKE ENUMERATION)
# ==============================================================================

_HOST_FONT_CACHE: Optional[Dict[str, Any]] = None


def detect_host_installed_fonts(force_refresh: bool = False) -> Dict[str, Any]:
    """
    Detects genuine fonts installed on the host OS without fabricating availability.
    Supports Linux/Termux (fc-list + /system/fonts + /usr/share/fonts),
    Windows (Registry / C:\\Windows\\Fonts filenames), and macOS (/System/Library/Fonts, /Library/Fonts).
    """
    global _HOST_FONT_CACHE
    if _HOST_FONT_CACHE is not None and not force_refresh:
        return _HOST_FONT_CACHE

    sys_name = platform.system().lower()
    detected_families: set = set()
    method = "filesystem_scan"

    # 1. Try fc-list on Linux / Termux / macOS if available
    try:
        proc = subprocess.run(
            ["fc-list", ":", "family"],
            capture_output=True,
            text=True,
            timeout=3.5,
        )
        if proc.returncode == 0 and proc.stdout:
            method = "fc-list"
            for line in proc.stdout.splitlines():
                for part in line.split(","):
                    clean = part.strip()
                    if clean:
                        detected_families.add(clean)
    except Exception:
        pass

    # 2. Scan standard OS font directories for exact font filenames if fc-list unavailable or supplementary
    font_dirs: List[str] = []
    if sys_name == "windows" or os.name == "nt":
        method = "windows_fonts_dir"
        win_dir = os.environ.get("WINDIR", r"C:\Windows")
        font_dirs.extend([
            os.path.join(win_dir, "Fonts"),
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts"),
        ])
    elif sys_name == "darwin":
        if method != "fc-list":
            method = "macos_fonts_dir"
        font_dirs.extend([
            "/System/Library/Fonts",
            "/System/Library/Fonts/Supplemental",
            "/Library/Fonts",
            os.path.expanduser("~/Library/Fonts"),
        ])
    else:
        if method != "fc-list":
            method = "posix_fonts_dir"
        font_dirs.extend([
            "/system/fonts",  # Android / Termux
            "/usr/share/fonts",
            "/usr/local/share/fonts",
            os.path.expanduser("~/.fonts"),
            os.path.expanduser("~/.local/share/fonts"),
        ])

    filename_hints = {
        "roboto": "Roboto",
        "notosans": "Noto Sans",
        "notocoloremoji": "Noto Color Emoji",
        "droidsans": "Droid Sans",
        "segoeui": "Segoe UI",
        "arial": "Arial",
        "calibri": "Calibri",
        "cambria": "Cambria",
        "consolas": "Consolas",
        "times": "Times New Roman",
        "verdana": "Verdana",
        "helvetica": "Helvetica",
        "helveticaneue": "Helvetica Neue",
        "sfpro": "SF Pro Text",
        "dejavusans": "DejaVu Sans",
        "liberationsans": "Liberation Sans",
        "ubuntu": "Ubuntu",
        "samsungone": "SamsungOne",
    }

    for d in font_dirs:
        if not d or not os.path.isdir(d):
            continue
        try:
            for root, _dirs, files in os.walk(d):
                for fn in files:
                    low = fn.lower()
                    if not low.endswith((".ttf", ".otf", ".ttc", ".woff", ".woff2")):
                        continue
                    stem = re.sub(r"[-_ ](regular|bold|italic|light|medium|thin|black|condensed|variable)$", "", os.path.splitext(low)[0])
                    compact = re.sub(r"[^a-z0-9]", "", stem)
                    for hint_key, canonical_name in filename_hints.items():
                        if hint_key in compact:
                            detected_families.add(canonical_name)
        except Exception:
            continue

    sorted_fonts = sorted(detected_families)
    _HOST_FONT_CACHE = {
        "host_os": platform.system(),
        "detection_method": method,
        "font_count": len(sorted_fonts),
        "installed_families": sorted_fonts,
    }
    return _HOST_FONT_CACHE


def evaluate_profile_font_consistency(
    typography: FontProfileSpec,
    host_fonts_info: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Compares a profile's expected system fonts against real host OS fonts.
    Never fakes availability: explicitly reports missing fonts, active fallback, and mismatch risk.
    """
    host_info = host_fonts_info or detect_host_installed_fonts()
    installed_lower = {f.lower(): f for f in host_info.get("installed_families", [])}

    available_expected: List[str] = []
    missing_expected: List[str] = []

    for fam in typography.expected_system_fonts:
        if fam.lower() in installed_lower:
            available_expected.append(installed_lower[fam.lower()])
        else:
            missing_expected.append(fam)

    # Determine which font in the fallback stack will actually resolve on host
    effective_fallback = typography.generic_family
    for candidate in (typography.primary_family,) + typography.fallback_stack:
        c_low = candidate.lower()
        if c_low in ("sans-serif", "serif", "monospace", "system-ui", "-apple-system", "blinkmacsystemfont"):
            continue
        if c_low in installed_lower:
            effective_fallback = installed_lower[c_low]
            break

    primary_clean = typography.primary_family.lstrip("-")
    primary_available = (
        primary_clean.lower() in installed_lower
        or (typography.primary_family == "-apple-system" and "sf pro text" in installed_lower)
    )

    mismatch_detected = len(missing_expected) > 0
    return {
        "host_os": host_info.get("host_os", platform.system()),
        "detection_method": host_info.get("detection_method", "unknown"),
        "primary_family": typography.primary_family,
        "css_font_family": typography.css_font_family,
        "primary_available_on_host": primary_available,
        "effective_host_fallback": effective_fallback,
        "available_expected_fonts": available_expected,
        "missing_expected_fonts": missing_expected,
        "mismatch_detected": mismatch_detected,
        "report": (
            f"Primary '{typography.primary_family}' available on host"
            if primary_available
            else f"Fallback active: '{typography.primary_family}' unavailable on {host_info.get('host_os')}, resolves to '{effective_fallback}'"
        ),
    }


# ==============================================================================
# 5. BROWSER RUNTIME FONT METRICS & CAPABILITY BOUNDARY REPORT
# ==============================================================================

BROWSER_FONT_DIAGNOSTIC_JS = """
async (spec) => {
    const families = Array.isArray(spec && spec.families) ? spec.families : ['Roboto', 'SF Pro Text', 'Segoe UI', 'Arial', 'sans-serif'];
    const sampleText = (spec && spec.sampleText) || 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789@#%&';
    const fontSize = (spec && spec.fontSize) || 16;

    const docFontsStatus = (document.fonts && document.fonts.status) ? document.fonts.status : 'unsupported';
    const docFontsSize = (document.fonts && typeof document.fonts.size === 'number') ? document.fonts.size : 0;

    const checkResults = {};
    for (const fam of families) {
        try {
            if (document.fonts && typeof document.fonts.check === 'function') {
                checkResults[fam] = Boolean(document.fonts.check(`${fontSize}px "${fam}"`));
            } else {
                checkResults[fam] = null;
            }
        } catch (e) {
            checkResults[fam] = false;
        }
    }

    const canvas = document.createElement('canvas');
    const ctx = canvas.getContext('2d');
    const canvasMetrics = {};
    if (ctx) {
        for (const fam of families) {
            ctx.font = `${fontSize}px "${fam}", sans-serif`;
            const m = ctx.measureText(sampleText);
            canvasMetrics[fam] = {
                width: Number(m.width.toFixed(3)),
                actualBoundingBoxAscent: typeof m.actualBoundingBoxAscent === 'number' ? Number(m.actualBoundingBoxAscent.toFixed(3)) : null,
                actualBoundingBoxDescent: typeof m.actualBoundingBoxDescent === 'number' ? Number(m.actualBoundingBoxDescent.toFixed(3)) : null,
            };
        }
    }

    return {
        documentFontsStatus: docFontsStatus,
        documentFontsLoadedCount: docFontsSize,
        documentFontsCheck: checkResults,
        canvasTextMetrics: canvasMetrics,
        viewport: {
            innerWidth: window.innerWidth,
            innerHeight: window.innerHeight,
            outerWidth: window.outerWidth,
            outerHeight: window.outerHeight,
            devicePixelRatio: window.devicePixelRatio,
        },
        screen: window.screen ? {
            width: window.screen.width,
            height: window.screen.height,
            availWidth: window.screen.availWidth,
            availHeight: window.screen.availHeight,
            colorDepth: window.screen.colorDepth,
            pixelDepth: window.screen.pixelDepth,
        } : null,
    };
}
"""


def run_browser_font_and_display_diagnostics(page, device_profile: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Executes real in-browser diagnostics against document.fonts and Canvas 2D measureText
    without spoofing or fabricating font availability.
    """
    typo = (device_profile or {}).get("typography") or {}
    families = list(typo.get("expected_system_fonts") or ["Roboto", "SF Pro Text", "Segoe UI", "Arial", "DejaVu Sans"])
    try:
        runtime = page.evaluate(
            BROWSER_FONT_DIAGNOSTIC_JS,
            {"families": families, "fontSize": int(typo.get("default_font_size_px", 16))},
        )
    except Exception as e:
        runtime = {"error": str(e)}

    host_report = (device_profile or {}).get("font_consistency") or {}
    return {
        "host_font_consistency": host_report,
        "browser_runtime": runtime,
        "emulation_boundaries": get_emulation_capability_matrix(),
    }


def get_emulation_capability_matrix() -> Dict[str, List[str]]:
    """
    Explicitly reports which attributes are genuinely emulated by Playwright/JS,
    which depend on the host OS/GPU, and which are unsupported in Chromium.
    """
    return {
        "real_emulated": [
            "CSS viewport dimensions (viewport.width / viewport.height)",
            "Screen & available screen dimensions (screen.width/height, availWidth/availHeight)",
            "Window outer dimensions & browser chrome delta (outerWidth/outerHeight)",
            "Device Pixel Ratio (window.devicePixelRatio & Playwright device_scale_factor)",
            "Touch & mobile media features (is_mobile, has_touch, maxTouchPoints, pointer: coarse)",
            "User-Agent, locale, timezone, Accept-Language, and Navigator platform/memory/cores",
        ],
        "host_dependent": [
            "Installed OS system font binaries (e.g., SF Pro / SamsungOne / Segoe UI fall back to host fonts if absent)",
            "Subpixel glyph rasterization, hinting, kerning, and Canvas 2D measureText widths",
            "Hardware GPU rasterizer behavior (underlying host GPU/SwiftShader executes WebGL shaders)",
            "OS-level emoji glyph bitmaps (Noto Color Emoji vs Apple Color Emoji vs Segoe UI Emoji)",
        ],
        "unsupported": [
            "Genuine Apple WebKit / JavaScriptCore engine execution on Windows/Linux/Android (Chromium Blink is used)",
            "Fabricating non-existent local font binaries into OS fontconfig / DirectWrite",
            "Bypassing browser-native document.fonts.check() or Canvas glyph rasterization fidelity",
        ],
    }


# ==============================================================================
# 6. PROFILE RESOLUTION & BACKWARD-COMPATIBLE ADAPTER
# ==============================================================================

def get_profile_spec(device_name: str, category_hint: Optional[str] = None) -> DeviceProfileSpec:
    if device_name in ALL_DEVICE_PROFILES:
        return ALL_DEVICE_PROFILES[device_name]
    cat = (category_hint or "android").lower()
    if cat == "ios":
        return IOS_PROFILES["iPhone 15"]
    if cat == "desktop":
        return DESKTOP_PROFILES["Windows 11 Desktop 1080p"]
    return ANDROID_PROFILES["Google Pixel 8"]


def resolve_centralized_device_profile(
    device_name: str,
    device_code: Optional[str] = None,
    is_ios: Optional[bool] = None,
    category: Optional[str] = None,
    zoom_factor: float = 1.0,
) -> Dict[str, Any]:
    """
    Resolves a centralized device profile into a validated dictionary ready for
    Playwright context creation, init scripts, and Telegram/CLI diagnostics.
    """
    if category is None:
        if device_name in DESKTOP_PROFILES:
            category = "desktop"
        elif is_ios is True or device_name in IOS_PROFILES:
            category = "ios"
        else:
            category = "android"

    spec = get_profile_spec(device_name, category_hint=category)
    disp = spec.display

    if zoom_factor != 1.0 and zoom_factor > 0:
        css_w = max(320, int(round(disp.css_width / zoom_factor)))
        css_h = max(240, int(round(disp.css_height / zoom_factor)))
    else:
        css_w = disp.css_width
        css_h = disp.css_height

    host_fonts = detect_host_installed_fonts()
    font_report = evaluate_profile_font_consistency(spec.typography, host_fonts)

    resolved: Dict[str, Any] = {
        "profile_id": spec.profile_id,
        "category": spec.category,
        "device_name": spec.device_name,
        "device_code": device_code or spec.device_code,
        "vendor": spec.vendor,
        "os_name": spec.os_name,
        "is_ios": (spec.category == "ios"),
        "is_mobile": spec.is_mobile,
        "has_touch": spec.has_touch,
        "viewport_width": css_w,
        "viewport_height": css_h,
        "screen_width": disp.screen_width,
        "screen_height": disp.screen_height,
        "avail_width": disp.avail_width,
        "avail_height": disp.avail_height,
        "outer_width": disp.outer_width,
        "outer_height": disp.outer_height,
        "device_scale_factor": disp.device_pixel_ratio,
        "color_depth": disp.color_depth,
        "pixel_depth": disp.pixel_depth,
        "zoom_factor": zoom_factor,
        "browser_chrome_top": disp.browser_chrome_top,
        "browser_chrome_bottom": disp.browser_chrome_bottom,
        "browser_chrome_side": disp.browser_chrome_side,
        "orientation_type": disp.orientation_type,
        "orientation_angle": disp.orientation_angle,
        "platform": spec.platform_navigator,
        "hardware_concurrency": spec.hardware_concurrency,
        "device_memory": spec.device_memory,
        "max_touch_points": spec.max_touch_points,
        "webgl_vendor": spec.webgl_vendor,
        "webgl_renderer": spec.webgl_renderer,
        "typography": {
            "primary_family": spec.typography.primary_family,
            "fallback_stack": list(spec.typography.fallback_stack),
            "expected_system_fonts": list(spec.typography.expected_system_fonts),
            "css_font_family": spec.typography.css_font_family,
            "default_font_size_px": spec.typography.default_font_size_px,
            "line_height_ratio": spec.typography.line_height_ratio,
        },
        "font_consistency": font_report,
    }

    validation = validate_device_profile(resolved)
    resolved["validation"] = validation
    return resolved


def build_display_diagnostics_summary(sample_profiles: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """
    Generates a concise, structured summary of device profile validation,
    host font availability, and emulation boundaries for CLI and Telegram panels.
    """
    if not sample_profiles:
        sample_profiles = [
            resolve_centralized_device_profile("iPhone 15 Pro", category="ios"),
            resolve_centralized_device_profile("Samsung Galaxy S24 Ultra", category="android"),
            resolve_centralized_device_profile("Windows 11 Desktop 1080p", category="desktop"),
        ]

    host_fonts = detect_host_installed_fonts()
    all_specs = list(ALL_DEVICE_PROFILES.values())
    all_validations = [
        validate_device_profile(resolve_centralized_device_profile(s.device_name, category=s.category))
        for s in all_specs
    ]
    valid_count = sum(1 for v in all_validations if v["valid"])

    return {
        "total_profiles": len(all_specs),
        "valid_profiles": valid_count,
        "invalid_profiles": len(all_specs) - valid_count,
        "catalog_counts": {
            "ios": len(IOS_PROFILES),
            "android": len(ANDROID_PROFILES),
            "desktop": len(DESKTOP_PROFILES),
        },
        "host_fonts": {
            "host_os": host_fonts.get("host_os"),
            "method": host_fonts.get("detection_method"),
            "count": host_fonts.get("font_count", 0),
            "sample": host_fonts.get("installed_families", [])[:8],
        },
        "samples": sample_profiles,
        "boundaries": get_emulation_capability_matrix(),
    }

_DP_IOS_PROFILES = IOS_PROFILES
_DP_ANDROID_PROFILES = ANDROID_PROFILES
_DP_DESKTOP_PROFILES = DESKTOP_PROFILES
_DP_ALL_PROFILES = ALL_DEVICE_PROFILES
_dp_resolve_centralized = resolve_centralized_device_profile
_dp_validate_profile = validate_device_profile
_dp_run_browser_diag = run_browser_font_and_display_diagnostics
_dp_build_diag_summary = build_display_diagnostics_summary
DEVICE_PROFILES_MODULE_AVAILABLE = True


def _resolve_device_profile(device_name, device_code, is_ios, category=None, zoom_factor=1.0):
    if DEVICE_PROFILES_MODULE_AVAILABLE:
        prof = _dp_resolve_centralized(
            device_name=device_name,
            device_code=device_code,
            is_ios=is_ios,
            category=category,
            zoom_factor=zoom_factor,
        )
        if not prof.get("validation", {}).get("valid", True):
            log_warn(f"Device profile validation warning ({device_name}): {prof['validation'].get('summary')}")
        return prof

    if is_ios:
        vw, vh, dpr = DEVICE_HARDWARE_SPECS.get(device_name, (393, 709, 3))
        sh = vh + 143
        ah = sh - 59
        return {
            "category": "ios",
            "device_name": device_name,
            "device_code": device_code,
            "is_ios": True,
            "is_mobile": True,
            "has_touch": True,
            "viewport_width": vw,
            "viewport_height": vh,
            "screen_width": vw,
            "screen_height": sh,
            "avail_width": vw,
            "avail_height": ah,
            "outer_width": vw,
            "outer_height": sh,
            "device_scale_factor": dpr,
            "color_depth": 24,
            "pixel_depth": 24,
            "zoom_factor": 1.0,
            "platform": "iPhone",
            "hardware_concurrency": 6,
            "device_memory": 6,
            "max_touch_points": 5,
            "webgl_vendor": "Apple Inc.",
            "webgl_renderer": "Apple GPU",
        }
    vw, vh, dpr = DEVICE_HARDWARE_SPECS.get(device_name, (412, 783, 2.625))
    sh = vh + 132
    ah = sh - 76
    is_pixel_or_exynos = device_name.startswith("Google Pixel") or "A54" in device_name or "A55" in device_name
    webgl_vendor = "ARM" if is_pixel_or_exynos else "Qualcomm"
    webgl_renderer = "Mali-G715" if is_pixel_or_exynos else "Adreno (TM) 740"
    return {
        "category": "android",
        "device_name": device_name,
        "device_code": device_code,
        "is_ios": False,
        "is_mobile": True,
        "has_touch": True,
        "viewport_width": vw,
        "viewport_height": vh,
        "screen_width": vw,
        "screen_height": sh,
        "avail_width": vw,
        "avail_height": ah,
        "outer_width": vw,
        "outer_height": sh,
        "device_scale_factor": dpr,
        "color_depth": 24,
        "pixel_depth": 24,
        "zoom_factor": 1.0,
        "platform": "Linux armv8l",
        "hardware_concurrency": 8,
        "device_memory": 8,
        "max_touch_points": 5,
        "webgl_vendor": webgl_vendor,
        "webgl_renderer": webgl_renderer,
    }


def build_geo_user_agent(geo, versions, forced_app=None):
    country = geo["country"]
    app = forced_app if forced_app else pick_app_for_region(country)
    if app == "Safari":
        is_ios = True
    elif app == "Chrome":
        is_ios = False
    else:
        if country in TIER1_WEST:
            ios_prob = 0.55
        elif country in EUROPE_REGIONS:
            ios_prob = 0.40
        else:
            ios_prob = 0.25
        is_ios = random.random() < ios_prob
    locale = geo["locale"]
    short_lang = geo["short_lang"]
    if is_ios:
        device_name, device_code, ios_list = random.choice(IPHONE_MODELS)
        os_ver = random.choice(ios_list)
        ios_dot = os_ver.replace("_", ".")
        ios_major_minor = ".".join(ios_dot.split(".")[:2])
        base = f"Mozilla/5.0 (iPhone; CPU iPhone OS {os_ver} like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/21G93"
        if app == "Safari":
            ua = f"Mozilla/5.0 (iPhone; CPU iPhone OS {os_ver} like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/{ios_major_minor} Mobile/15E148 Safari/604.1"
        elif app == "Facebook":
            ver = random.choice(versions["facebook"])
            ua = f"{base} [FBAN/FBIOS;FBAV/{ver};FBBV/{random.randint(600000000, 699999999)};FBDV/{device_code};FBMD/iPhone;FBSN/iOS;FBSV/{ios_dot};FBSS/3;FBID/phone;FBLC/{locale};FBOP/5]"
        elif app == "Messenger":
            ver = random.choice(versions["messenger"])
            ua = f"{base} [FBAN/MessengerForiOS;FBAV/{ver};FBDV/{device_code};FBSN/iOS;FBSV/{ios_dot};FBLC/{locale};]"
        elif app == "Instagram":
            ver = random.choice(versions["instagram"])
            ua = f"{base} Instagram {ver} ({device_code}; iOS {ios_dot}; {locale}; {short_lang}; scale=3.00; 1290x2796; {random.randint(600000000, 699999999)})"
        elif app == "X":
            ver = random.choice(versions.get("x", DEFAULT_VERSIONS["x"]))
            ua = f"{base} Twitter for iPhone/{ver} ({device_code}; iOS {ios_dot}; {locale})"
        else:
            ver = random.choice(versions["tiktok"])
            ua = f"{base} musical_ly_{ver} JsSdk/2.0 NetType/WIFI Channel/App Store ByteLocale/{short_lang} Region/{country}"
        device_profile = _resolve_device_profile(device_name, device_code, is_ios=True)
        return f"iOS {ios_dot} ({device_name})", app, ua, device_profile

    device_name, device_code, and_list = pick_android_device(country)
    device_code = localize_samsung_code(device_name, device_code, country)
    os_ver = random.choice(and_list)
    chrome_ver = random.choice(versions["chrome"])
    if app == "Chrome":
        ua = f"Mozilla/5.0 (Linux; Android {os_ver}; {device_code}) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{chrome_ver} Mobile Safari/537.36"
        device_profile = _resolve_device_profile(device_name, device_code, is_ios=False)
        return f"Android {os_ver} ({device_name})", app, ua, device_profile
    base = f"Mozilla/5.0 (Linux; Android {os_ver}; {device_code}; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/{chrome_ver} Mobile Safari/537.36"
    if app == "Facebook":
        ver = random.choice(versions["facebook"])
        ua = f"{base} [FB_IAB/FB4A;FBAV/{ver};IABMV/1;]"
    elif app == "Messenger":
        ver = random.choice(versions["messenger"])
        ua = f"{base} [FB_IAB/FB4A;FBAN/Orca-Android;FBAV/{ver};IABMV/1;]"
    elif app == "Instagram":
        ver = random.choice(versions["instagram"])
        ua = f"{base} Instagram {ver} Android (34/{os_ver}; 420dpi; 1080x2400; {device_code}; {locale}; {random.randint(600000000, 699999999)})"
    elif app == "X":
        ver = random.choice(versions.get("x", DEFAULT_VERSIONS["x"]))
        ua = f"{base} TwitterAndroid/{ver} ({device_code}; Android {os_ver}; {locale})"
    else:
        ver = random.choice(versions["tiktok"])
        ua = f"{base} BytedanceWebview/d8a21c6 musical_ly_{ver} ByteLocale/{short_lang} Region/{country}"
    device_profile = _resolve_device_profile(device_name, device_code, is_ios=False)
    return f"Android {os_ver} ({device_name})", app, ua, device_profile


# ==============================================================================
# INPUT & PACERS
# ==============================================================================
def ask(color, label, default="", allow_back=False, allow_quit=False):
    parts = []
    if default != "":
        parts.append(f"Enter={default}")
    if allow_back:
        parts.append("#=Back")
    if allow_quit:
        parts.append("Q=Exit")
    hint = f" {C.DIM}[{' | '.join(parts)}]{C.RESET}" if parts else ""
    try:
        val = input(f"{color}{label}{C.RESET}{hint}: ").strip()
        if allow_quit and val.lower() in ("q", "quit", "exit"):
            _graceful_shutdown_cleanup()
            sys.exit(0)
        if allow_back and val.lower() in ("#", "b", "back"):
            return BACK_TOKEN
        return val if val != "" else str(default)
    except (EOFError, KeyboardInterrupt):
        if allow_quit:
            _graceful_shutdown_cleanup()
            sys.exit(0)
        return str(default)


def parse_referers(raw_ref):
    s = str(raw_ref or "").strip()
    if not s or s.lower() == "auto":
        return []
    refs = []
    for item in s.split(","):
        u = item.strip()
        if u:
            refs.append(u if u.startswith(("http://", "https://")) else "https://" + u)
    return refs


def _to_seconds(token):
    t = str(token or "").strip().lower()
    mult = 1.0
    if t.endswith("h"):
        mult = 3600.0; t = t[:-1].strip()
    elif t.endswith("m"):
        mult = 60.0; t = t[:-1].strip()
    elif t.endswith("s"):
        t = t[:-1].strip()
    return max(0.0, float(t) * mult)


def parse_delay(raw_delay):
    s = str(raw_delay or "").strip()
    if "-" in s:
        parts = s.split("-", 1)
        try:
            a = _to_seconds(parts[0]); b = max(a, _to_seconds(parts[1]))
            return a, b
        except ValueError:
            return 1.0, 10.0
    try:
        v = _to_seconds(s)
        if v == 0:
            return 0.0, 0.0
        return (1.0, v) if v >= 1.0 else (0.0, v)
    except ValueError:
        return 1.0, 10.0


def parse_int_range(raw_val, default_min=3, default_max=10):
    s = str(raw_val or "").strip()
    if "-" in s:
        parts = s.split("-", 1)
        try:
            a = max(1, int(parts[0].strip())); b = max(a, int(parts[1].strip()))
            return a, b
        except ValueError:
            return default_min, default_max
    try:
        v = max(1, int(s)); return 1, v
    except ValueError:
        return default_min, default_max


class SmartBurstPacer:
    def __init__(self, total_target, burst_min=3, burst_max=10, gap_min=2.0, gap_max=20.0, cooldown_min=900.0, cooldown_max=2700.0, daily_cap=0):
        self.daily_cap = max(0, int(daily_cap))
        self.effective_total = min(total_target, self.daily_cap) if self.daily_cap > 0 else total_target
        self.burst_min = max(1, int(burst_min))
        self.burst_max = max(self.burst_min, int(burst_max))
        self.gap_min = max(0.0, float(gap_min))
        self.gap_max = max(self.gap_min, float(gap_max))
        self.cooldown_min = max(0.0, float(cooldown_min))
        self.cooldown_max = max(self.cooldown_min, float(cooldown_max))
        self.burst_num = 1
        self.burst_done = 0
        self.burst_target = min(random.randint(self.burst_min, self.burst_max), max(1, self.effective_total))

    def record_step(self):
        self.burst_done += 1

    def status_label(self):
        return f"Burst #{self.burst_num} ({self.burst_done}/{self.burst_target})"

    def _next_intra_gap(self):
        if self.gap_max <= self.gap_min:
            return round(self.gap_min, 1)
        split = self.gap_min + (self.gap_max - self.gap_min) * 0.35
        if random.random() < 0.60:
            return round(random.uniform(self.gap_min, split), 1)
        return round(random.uniform(split, self.gap_max), 1)

    def next_wait(self, remaining):
        if remaining <= 0:
            return "done", 0.0
        if self.burst_done >= self.burst_target:
            cd = round(random.uniform(self.cooldown_min, self.cooldown_max), 1)
            self.burst_num += 1
            self.burst_done = 0
            self.burst_target = min(random.randint(self.burst_min, self.burst_max), remaining)
            return "cooldown", cd
        return "intra", self._next_intra_gap()

    def to_dict(self):
        return {
            "type": "burst", "total_target": self.effective_total,
            "burst_min": self.burst_min, "burst_max": self.burst_max,
            "gap_min": self.gap_min, "gap_max": self.gap_max,
            "cooldown_min": self.cooldown_min, "cooldown_max": self.cooldown_max,
            "daily_cap": self.daily_cap,
        }


FALLBACK_TZ_OFFSETS = {
    "America/New_York": -5.0, "America/Chicago": -6.0, "America/Denver": -7.0,
    "America/Los_Angeles": -8.0, "America/Toronto": -5.0, "Europe/London": 0.0,
    "Europe/Amsterdam": 1.0, "Europe/Berlin": 1.0, "Europe/Paris": 1.0,
    "Europe/Madrid": 1.0, "Asia/Kolkata": 5.5, "Asia/Dhaka": 6.0,
    "Asia/Tokyo": 9.0, "Australia/Sydney": 10.0,
}


def get_local_time_in_tz(tz_name):
    try:
        from zoneinfo import ZoneInfo
        now = datetime.datetime.now(ZoneInfo(tz_name))
        return now, now.hour
    except Exception:
        offset_h = FALLBACK_TZ_OFFSETS.get(tz_name, 0.0)
        tz = datetime.timezone(datetime.timedelta(hours=offset_h))
        now = datetime.datetime.now(tz)
        return now, now.hour


class TimezoneSchedulePacer:
    def __init__(self, total_target, duration_sec, tz_name="America/New_York"):
        self.effective_total = max(1, int(total_target))
        self.duration_sec = max(60.0, float(duration_sec))
        self.tz_name = tz_name
        self.start_ts = time.perf_counter()
        self.end_ts = self.start_ts + self.duration_sec
        self.burst_num = 1
        self.burst_target = self.effective_total

    def record_step(self):
        pass

    def phase_info(self):
        now_dt, hr = get_local_time_in_tz(self.tz_name)
        time_str = now_dt.strftime("%I:%M %p")
        if 9 <= hr < 22:
            return time_str, "Daytime", (0.45, 0.85)
        if 6 <= hr < 9 or 22 <= hr <= 23:
            return time_str, "Transition", (0.85, 1.35)
        return time_str, "Night", (1.80, 3.20)

    def status_label(self):
        t_str, phase, _ = self.phase_info()
        return f"TZ {t_str} | {phase}"

    def next_wait(self, remaining):
        if remaining <= 0:
            return "done", 0.0
        rem_time = max(1.0, self.end_ts - time.perf_counter())
        base_avg = rem_time / remaining
        _, _, (low_m, high_m) = self.phase_info()
        delay = round(max(1.0, min(rem_time, base_avg * random.uniform(low_m, high_m))), 1)
        return "schedule", delay

    def to_dict(self):
        return {"type": "schedule", "total_target": self.effective_total, "duration_sec": self.duration_sec, "tz_name": self.tz_name}


def pacer_from_dict(d):
    if not isinstance(d, dict):
        return None
    try:
        if d.get("type") == "burst":
            return SmartBurstPacer(
                total_target=d.get("total_target", DEFAULT_CLICKS),
                burst_min=d.get("burst_min", 3), burst_max=d.get("burst_max", 10),
                gap_min=d.get("gap_min", 2.0), gap_max=d.get("gap_max", 20.0),
                cooldown_min=d.get("cooldown_min", 900.0), cooldown_max=d.get("cooldown_max", 2700.0),
                daily_cap=d.get("daily_cap", 0),
            )
        if d.get("type") == "schedule":
            return TimezoneSchedulePacer(
                total_target=d.get("total_target", DEFAULT_CLICKS),
                duration_sec=d.get("duration_sec", 86400.0),
                tz_name=d.get("tz_name", "America/New_York"),
            )
    except Exception:
        return None
    return None


def configure_timezone_schedule(total_target):
    print(f"\n  {C.CYAN}{C.BOLD}[ TIMEZONE SCHEDULE ]{C.RESET}  {C.DIM}('#' = Back){C.RESET}")
    print(f"  {C.DIM}Presets: US, GB, CA, NL, DE{C.RESET}")
    raw_tz, raw_dur, s_step = "US", "24h", 0
    while s_step <= 1:
        if s_step == 0:
            ans = ask(C.CYAN, "  a. Country/Timezone", raw_tz, allow_back=True)
            if ans == BACK_TOKEN:
                return BACK_TOKEN
            raw_tz = ans; s_step = 1
        elif s_step == 1:
            ans = ask(C.YELLOW, "  b. Duration (24h, 12h, 6h)", raw_dur, allow_back=True)
            if ans == BACK_TOKEN:
                s_step = 0; continue
            raw_dur = ans; s_step = 2
    cc = raw_tz.strip().upper()
    tz_name = COUNTRY_LOCALES[cc][3] if cc in COUNTRY_LOCALES else raw_tz.strip()
    try:
        dur_sec = max(60.0, _to_seconds(raw_dur))
    except Exception:
        dur_sec = 86400.0
    return TimezoneSchedulePacer(total_target=total_target, duration_sec=dur_sec, tz_name=tz_name)


def configure_smart_burst(total_target):
    print(f"\n  {C.CYAN}{C.BOLD}[ SMART BURST PACING ]{C.RESET}  {C.DIM}('#' = Back){C.RESET}")
    raw_burst, raw_gap, raw_cooldown, raw_cap = "3-10", "2-20", "15m-45m", "0"
    b_step = 0
    while b_step <= 3:
        if b_step == 0:
            ans = ask(C.CYAN, "  a. Burst wave size", raw_burst, allow_back=True)
            if ans == BACK_TOKEN: return BACK_TOKEN
            raw_burst = ans; b_step = 1
        elif b_step == 1:
            ans = ask(C.YELLOW, "  b. Intra-burst gap (s)", raw_gap, allow_back=True)
            if ans == BACK_TOKEN: b_step = 0; continue
            raw_gap = ans; b_step = 2
        elif b_step == 2:
            ans = ask(C.MAGENTA, "  c. Cooldown break", raw_cooldown, allow_back=True)
            if ans == BACK_TOKEN: b_step = 1; continue
            raw_cooldown = ans; b_step = 3
        elif b_step == 3:
            ans = ask(C.GREEN, "  d. Safety cap (0=none)", raw_cap, allow_back=True)
            if ans == BACK_TOKEN: b_step = 2; continue
            raw_cap = ans; b_step = 4
    b_min, b_max = parse_int_range(raw_burst, 3, 10)
    g_min, g_max = parse_delay(raw_gap)
    c_min, c_max = parse_delay(raw_cooldown)
    cap = _safe_int(raw_cap, 0, min_v=0)
    return SmartBurstPacer(
        total_target=total_target, burst_min=b_min, burst_max=b_max,
        gap_min=g_min, gap_max=g_max, cooldown_min=c_min, cooldown_max=c_max, daily_cap=cap,
    )


# ==============================================================================
# CONFIG / RESUME / SINGLE-MESSAGE LIVE TELEGRAM DASHBOARD
# ==============================================================================
def save_last_config(cfg):
    try:
        with open(LAST_CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(_normalize_profile_cfg(cfg), f, indent=2)
    except Exception:
        pass


def load_last_config():
    if os.path.isfile(LAST_CONFIG_FILE):
        try:
            with open(LAST_CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and data.get("urls"):
                return _normalize_profile_cfg(data)
        except Exception:
            pass
    return None


def save_resume_state(state):
    try:
        with open(RESUME_STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
    except Exception:
        pass


def load_resume_state():
    if os.path.isfile(RESUME_STATE_FILE):
        try:
            with open(RESUME_STATE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get("cfg"), dict) and data.get("done", 0) < data.get("total", 0):
                data["cfg"] = _normalize_profile_cfg(data["cfg"])
                return data
        except Exception:
            pass
    return None


def clear_resume_state():
    try:
        if os.path.isfile(RESUME_STATE_FILE):
            os.remove(RESUME_STATE_FILE)
    except Exception:
        pass


def load_telegram_config():
    if os.path.isfile(TELEGRAM_CONFIG_FILE):
        try:
            with open(TELEGRAM_CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and data.get("bot_token") and data.get("chat_id"):
                return data
        except Exception:
            pass
    return None


def _tg_esc(val):
    return html.escape(str(val), quote=False)


def _tg_urlopen(req, timeout=10):
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.URLError as err:
        if "CERTIFICATE_VERIFY_FAILED" in str(err):
            return urllib.request.urlopen(req, timeout=timeout, context=ssl._create_unverified_context())
        raise


def _tg_api_call(bot_token, method, params):
    api_url = f"https://api.telegram.org/bot{bot_token.strip()}/{method}"
    payload = urllib.parse.urlencode(params).encode("utf-8")
    req = urllib.request.Request(api_url, data=payload, method="POST")
    with _tg_urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def send_telegram_message(bot_token, chat_id, message_text, parse_mode="HTML", reply_markup=None):
    params = {"chat_id": str(chat_id).strip(), "text": message_text, "disable_web_page_preview": "true"}
    if parse_mode:
        params["parse_mode"] = parse_mode
    if reply_markup is not None:
        params["reply_markup"] = json.dumps(reply_markup) if not isinstance(reply_markup, str) else reply_markup
    try:
        res = _tg_api_call(bot_token, "sendMessage", params)
        if res.get("ok"):
            mid = res.get("result", {}).get("message_id", True)
            if isinstance(mid, int) and "_REMOTE_CTRL" in globals():
                try:
                    _REMOTE_CTRL.track_bot_message_id(mid)
                except Exception:
                    pass
            return mid
        return False
    except urllib.error.HTTPError:
        if parse_mode:
            return send_telegram_message(bot_token, chat_id, re.sub(r"<[^>]+>", "", message_text), parse_mode=None, reply_markup=reply_markup)
        raise


def edit_telegram_message(bot_token, chat_id, message_id, message_text, parse_mode="HTML", reply_markup=None):
    params = {
        "chat_id": str(chat_id).strip(),
        "message_id": int(message_id),
        "text": message_text,
        "disable_web_page_preview": "true",
    }
    if parse_mode:
        params["parse_mode"] = parse_mode
    if reply_markup is not None:
        params["reply_markup"] = json.dumps(reply_markup) if not isinstance(reply_markup, str) else reply_markup
    try:
        res = _tg_api_call(bot_token, "editMessageText", params)
        return bool(res.get("ok"))
    except urllib.error.HTTPError as err:
        try:
            err_body = err.read().decode("utf-8", errors="ignore").lower()
            if "message is not modified" in err_body:
                return True
        except Exception:
            pass
        return False
    except Exception:
        return False


def answer_telegram_callback(bot_token, callback_query_id, text=""):
    if not bot_token or not callback_query_id:
        return
    try:
        params = {"callback_query_id": str(callback_query_id)}
        if text:
            params["text"] = str(text)[:180]
        _tg_api_call(bot_token, "answerCallbackQuery", params)
    except Exception:
        pass


LOG_DIR = os.path.join(BASE_DIR, "logs")
TRAFFIC_LOG_FILE = os.path.join(LOG_DIR, "traffic.log")
AUDIT_LOG_FILE = os.path.join(LOG_DIR, "tg_audit.log")
_APP_START_TS = time.perf_counter()
_FILE_LOG_LOCK = threading.Lock()


def _append_rotating_line(filepath, level, msg, max_bytes=2_000_000, backup_count=3):
    """Thread-safe rotating file writer without adding external dependencies."""
    try:
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        with _FILE_LOG_LOCK:
            if os.path.isfile(filepath) and os.path.getsize(filepath) >= max_bytes:
                for idx in range(backup_count - 1, 0, -1):
                    src_b = f"{filepath}.{idx}"
                    dst_b = f"{filepath}.{idx + 1}"
                    if os.path.isfile(src_b):
                        if os.path.isfile(dst_b):
                            os.remove(dst_b)
                        os.replace(src_b, dst_b)
                first_b = f"{filepath}.1"
                if os.path.isfile(first_b):
                    os.remove(first_b)
                os.replace(filepath, first_b)
            ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            clean_msg = _strip_ansi(str(msg or "")).replace("\r", " ").replace("\n", " ").strip()
            with open(filepath, "a", encoding="utf-8") as f:
                f.write(f"[{ts}] [{level}] {clean_msg}\n")
    except Exception:
        pass


def log_info(msg):
    _append_rotating_line(TRAFFIC_LOG_FILE, "INFO", msg)


def log_warn(msg):
    _append_rotating_line(TRAFFIC_LOG_FILE, "WARN", msg)


def log_err(msg):
    _append_rotating_line(TRAFFIC_LOG_FILE, "ERROR", msg)


def log_tg_audit(actor_id, action, detail=""):
    """Records authorized/unauthorized Telegram control actions safely (never logs secrets)."""
    safe_detail = re.sub(r"\b\d{6,}:[A-Za-z0-9_-]{20,}\b", "[REDACTED_TOKEN]", str(detail or ""))
    _append_rotating_line(AUDIT_LOG_FILE, "AUDIT", f"actor={actor_id} action={action} {safe_detail}".strip())


def read_tail_lines(filepath, max_lines=120):
    """Returns the last `max_lines` from a text log file safely."""
    if not os.path.isfile(filepath):
        return []
    try:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()
        return [ln.rstrip("\r\n") for ln in lines[-max_lines:]]
    except Exception:
        return []


def send_telegram_document(bot_token, chat_id, file_path, caption=""):
    """Sends a local file (such as logs) to Telegram via multipart/form-data."""
    if not bot_token or not chat_id or not os.path.isfile(file_path):
        return False
    boundary = f"----TgBoundary{random.randint(100000, 999999)}"
    filename = os.path.basename(file_path)
    try:
        with open(file_path, "rb") as f:
            file_bytes = f.read()
        parts = []
        for k, v in (("chat_id", str(chat_id).strip()), ("caption", str(caption or "")[:900])):
            if v:
                parts.append(
                    f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode("utf-8")
                )
        parts.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"document\"; filename=\"{filename}\"\r\n"
            f"Content-Type: text/plain\r\n\r\n".encode("utf-8")
        )
        parts.append(file_bytes)
        parts.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
        body = b"".join(parts)
        api_url = f"https://api.telegram.org/bot{bot_token.strip()}/sendDocument"
        req = urllib.request.Request(
            api_url,
            data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            method="POST",
        )
        with _tg_urlopen(req, timeout=20) as resp:
            res = json.loads(resp.read().decode("utf-8"))
            return bool(res.get("ok"))
    except Exception:
        return False


def _fmt_bytes_human(num_bytes):
    if not isinstance(num_bytes, (int, float)) or num_bytes < 0:
        return "Unavailable"
    val = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if val < 1024.0 or unit == "TB":
            return f"{val:.2f} {unit}" if unit != "B" else f"{int(val)} B"
        val /= 1024.0
    return "Unavailable"


def _get_cpu_name_real():
    """Fetches real CPU model name without guessing."""
    import platform
    try:
        if os.name == "nt":
            try:
                import winreg
                key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
                val, _ = winreg.QueryValueEx(key, "ProcessorNameString")
                winreg.CloseKey(key)
                if val and str(val).strip():
                    return str(val).strip()
            except Exception:
                pass
        elif os.path.isfile("/proc/cpuinfo"):
            with open("/proc/cpuinfo", "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if ":" in line and line.split(":", 1)[0].strip().lower() in ("model name", "hardware", "processor"):
                        cand = line.split(":", 1)[1].strip()
                        if cand and not cand.isdigit():
                            return cand
        proc = platform.processor()
        if proc and proc.strip():
            return proc.strip()
    except Exception:
        pass
    return "Unavailable"


def _get_cpu_usage_real():
    """Samples real CPU utilization percentage when supported by OS/psutil."""
    try:
        import psutil  # optional
        return f"{psutil.cpu_percent(interval=0.2):.1f}%"
    except Exception:
        pass
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes

            class FILETIME(ctypes.Structure):
                _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]

            def _ft_to_int(ft):
                return (ft.dwHighDateTime << 32) | ft.dwLowDateTime

            idle1, kern1, user1 = FILETIME(), FILETIME(), FILETIME()
            idle2, kern2, user2 = FILETIME(), FILETIME(), FILETIME()
            if ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle1), ctypes.byref(kern1), ctypes.byref(user1)):
                time.sleep(0.2)
                if ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle2), ctypes.byref(kern2), ctypes.byref(user2)):
                    d_idle = _ft_to_int(idle2) - _ft_to_int(idle1)
                    d_kern = _ft_to_int(kern2) - _ft_to_int(kern1)
                    d_user = _ft_to_int(user2) - _ft_to_int(user1)
                    total_sys = d_kern + d_user
                    if total_sys > 0:
                        busy = max(0.0, min(100.0, ((total_sys - d_idle) * 100.0) / total_sys))
                        return f"{busy:.1f}%"
        elif os.path.isfile("/proc/stat"):
            def _read_proc_stat():
                with open("/proc/stat", "r", encoding="utf-8") as f:
                    parts = f.readline().split()[1:]
                vals = [int(x) for x in parts[:8]]
                idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
                return idle, sum(vals)

            i1, t1 = _read_proc_stat()
            time.sleep(0.2)
            i2, t2 = _read_proc_stat()
            dt = t2 - t1
            if dt > 0:
                busy = max(0.0, min(100.0, ((dt - (i2 - i1)) * 100.0) / dt))
                return f"{busy:.1f}%"
    except Exception:
        pass
    return "Unavailable"


def _get_ram_info_real():
    """Returns real (total, used, available, pct_str) or ('Unavailable', ...) if unreadable."""
    try:
        import psutil  # optional
        vm = psutil.virtual_memory()
        used_real = vm.total - vm.available
        return (
            _fmt_bytes_human(vm.total),
            _fmt_bytes_human(used_real),
            _fmt_bytes_human(vm.available),
            f"{vm.percent:.1f}%",
        )
    except Exception:
        pass
    try:
        if os.name == "nt":
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                tot = int(stat.ullTotalPhys)
                avail = int(stat.ullAvailPhys)
                used = max(0, tot - avail)
                pct = (used * 100.0 / tot) if tot > 0 else 0.0
                return _fmt_bytes_human(tot), _fmt_bytes_human(used), _fmt_bytes_human(avail), f"{pct:.1f}%"
        elif os.path.isfile("/proc/meminfo"):
            mem = {}
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for line in f:
                    if ":" in line:
                        k, v = line.split(":", 1)
                        num = re.findall(r"\d+", v)
                        if num:
                            mem[k.strip()] = int(num[0]) * 1024
            tot = mem.get("MemTotal")
            avail = mem.get("MemAvailable")
            if avail is None and "MemFree" in mem:
                avail = mem.get("MemFree", 0) + mem.get("Buffers", 0) + mem.get("Cached", 0)
            if tot and avail is not None:
                used = max(0, tot - avail)
                pct = (used * 100.0 / tot) if tot > 0 else 0.0
                return _fmt_bytes_human(tot), _fmt_bytes_human(used), _fmt_bytes_human(avail), f"{pct:.1f}%"
    except Exception:
        pass
    return "Unavailable", "Unavailable", "Unavailable", "Unavailable"


def _get_system_uptime_real():
    """Returns real host OS uptime or 'Unavailable'."""
    try:
        if os.name == "nt":
            import ctypes
            ms = ctypes.windll.kernel32.GetTickCount64()
            if ms > 0:
                return _fmt_time(ms / 1000.0).strip()
        elif os.path.isfile("/proc/uptime"):
            with open("/proc/uptime", "r", encoding="utf-8") as f:
                up_sec = float(f.read().split()[0])
            return _fmt_time(up_sec).strip()
    except Exception:
        pass
    return "Unavailable"


def check_internet_connectivity(timeout=3.5):
    """Performs a live network check against public endpoints and measures latency."""
    start = time.perf_counter()
    for host, port in (("1.1.1.1", 53), ("8.8.8.8", 53), ("api.telegram.org", 443)):
        try:
            with socket.create_connection((host, port), timeout=timeout):
                ms = round((time.perf_counter() - start) * 1000, 1)
                return True, f"Online ({ms}ms via {host})"
        except Exception:
            continue
    return False, "Offline / Unreachable"


def collect_pc_system_info():
    """Collects verified host & process metrics without fabricating unavailable fields."""
    import platform
    os_name = platform.system() or "Unavailable"
    os_rel = platform.release() or ""
    os_ver = platform.version() or ""
    os_full = f"{os_name} {os_rel}".strip() if os_name != "Unavailable" else "Unavailable"
    if os_ver and os_ver not in os_full:
        os_full = f"{os_full} ({os_ver[:42]})"

    py_ver = platform.python_version()
    cpu_name = _get_cpu_name_real()
    cpu_cores = os.cpu_count()
    cpu_cores_str = str(cpu_cores) if isinstance(cpu_cores, int) and cpu_cores > 0 else "Unavailable"
    cpu_usage = _get_cpu_usage_real()

    ram_tot, ram_used, ram_avail, ram_pct = _get_ram_info_real()

    try:
        du = shutil.disk_usage(BASE_DIR)
        disk_tot = _fmt_bytes_human(du.total)
        disk_used = _fmt_bytes_human(du.used)
        disk_free = _fmt_bytes_human(du.free)
        disk_pct = f"{(du.used * 100.0 / du.total):.1f}%" if du.total > 0 else "Unavailable"
    except Exception:
        disk_tot = disk_used = disk_free = disk_pct = "Unavailable"

    sys_uptime = _get_system_uptime_real()
    proc_runtime = _fmt_time(max(0.0, time.perf_counter() - _APP_START_TS)).strip()
    cwd_path = os.getcwd()
    pid_val = os.getpid()
    net_ok, net_str = check_internet_connectivity(timeout=2.5)
    lib_ok, br_ok, pw_msg = get_playwright_status()

    return {
        "os": os_full,
        "python": py_ver,
        "cpu_name": cpu_name,
        "cpu_usage": cpu_usage,
        "cpu_cores": cpu_cores_str,
        "ram_total": ram_tot,
        "ram_used": ram_used,
        "ram_avail": ram_avail,
        "ram_pct": ram_pct,
        "disk_total": disk_tot,
        "disk_used": disk_used,
        "disk_free": disk_free,
        "disk_pct": disk_pct,
        "sys_uptime": sys_uptime,
        "proc_runtime": proc_runtime,
        "cwd": cwd_path,
        "pid": pid_val,
        "app_version": SCRIPT_VERSION,
        "internet": net_str,
        "internet_ok": net_ok,
        "deps": {
            "playwright": "Ready" if (lib_ok and br_ok) else pw_msg,
            "stealth": "Installed" if STEALTH_AVAILABLE else "Not Installed",
            "curl_cffi": "Installed" if CURL_CFFI_AVAILABLE else "Not Installed",
        },
    }


def configure_telegram_menu_button(bot_token, chat_id=""):
    """Registers clean commands inside Telegram's native side Menu button next to the input box."""
    if not bot_token:
        return
    commands = [
        {"command": "menu", "description": "Open Main Menu"},
        {"command": "status", "description": "Live Runtime Status"},
        {"command": "settings", "description": "Settings & System Info"},
        {"command": "pause", "description": "Pause active session"},
        {"command": "resume", "description": "Resume paused session"},
        {"command": "stop", "description": "Stop active session"},
    ]
    try:
        _tg_api_call(bot_token, "setMyCommands", {"commands": json.dumps(commands)})
    except Exception:
        pass
    try:
        menu_btn_payload = {"menu_button": json.dumps({"type": "commands"})}
        if chat_id:
            menu_btn_payload["chat_id"] = str(chat_id).strip()
        _tg_api_call(bot_token, "setChatMenuButton", menu_btn_payload)
    except Exception:
        pass


def build_remove_reply_keyboard():
    """Removes custom bottom reply keyboard buttons so only Telegram's native Menu icon shows."""
    return {"remove_keyboard": True}


def download_telegram_txt_document(bot_token, file_id, orig_filename="tg_proxies.txt"):
    """Downloads a .txt document sent to the Telegram bot and saves it into BASE_DIR."""
    if not bot_token or not file_id:
        return ""
    try:
        res = _tg_api_call(bot_token, "getFile", {"file_id": str(file_id)})
        if not res.get("ok"):
            return ""
        file_path = (res.get("result") or {}).get("file_path", "")
        if not file_path:
            return ""
        dl_url = f"https://api.telegram.org/file/bot{bot_token.strip()}/{file_path}"
        req = urllib.request.Request(dl_url, headers={"User-Agent": "Mozilla/5.0"})
        with _tg_urlopen(req, timeout=15) as resp:
            raw_bytes = resp.read()
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", os.path.basename(orig_filename or "tg_proxies.txt"))
        if not safe_name.lower().endswith(".txt"):
            safe_name += ".txt"
        _ensure_proxies_dir()
        dest_path = os.path.join(PROXIES_DIR, safe_name)
        with open(dest_path, "wb") as f:
            f.write(raw_bytes)
        return f"proxies/{safe_name}"
    except Exception:
        return ""


TELEGRAM_OFFSET_FILE = os.path.join(BASE_DIR, "tg_offset.json")
TELEGRAM_PANEL_FILE = os.path.join(BASE_DIR, "tg_panel.json")


def _load_saved_tg_offset():
    try:
        if os.path.isfile(TELEGRAM_OFFSET_FILE):
            with open(TELEGRAM_OFFSET_FILE, "r", encoding="utf-8") as f:
                return _safe_int(json.load(f).get("offset", 0), 0, min_v=0)
    except Exception:
        pass
    return 0


def _save_tg_offset(offset_val):
    try:
        with open(TELEGRAM_OFFSET_FILE, "w", encoding="utf-8") as f:
            json.dump({"offset": int(offset_val)}, f)
    except Exception:
        pass


def _load_saved_tg_panel_state():
    try:
        if os.path.isfile(TELEGRAM_PANEL_FILE):
            with open(TELEGRAM_PANEL_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                mid = data.get("panel_msg_id")
                panel_mid = int(mid) if isinstance(mid, int) and mid > 0 else None
                tracked = [int(x) for x in (data.get("tracked_msg_ids") or []) if isinstance(x, int) and x > 0]
                if panel_mid and panel_mid not in tracked:
                    tracked.append(panel_mid)
                return panel_mid, tracked[-80:]
    except Exception:
        pass
    return None, []


def _load_saved_panel_msg_id():
    mid, _ = _load_saved_tg_panel_state()
    return mid


def _save_panel_msg_id(mid, tracked_ids=None):
    try:
        _, existing_tracked = _load_saved_tg_panel_state()
        merged = list(tracked_ids) if tracked_ids is not None else existing_tracked
        if isinstance(mid, int) and mid > 0 and mid not in merged:
            merged.append(mid)
        with open(TELEGRAM_PANEL_FILE, "w", encoding="utf-8") as f:
            json.dump({
                "panel_msg_id": int(mid) if isinstance(mid, int) and mid > 0 else None,
                "tracked_msg_ids": merged[-80:],
            }, f)
    except Exception:
        pass


def _render_progress_bar_tg(done, total, width=12):
    tot = max(1, int(total))
    pct = min(100.0, (max(0, int(done)) / float(tot)) * 100.0)
    filled = max(0, min(width, int(round((pct / 100.0) * width))))
    return f"[{'█' * filled}{'░' * (width - filled)}] {pct:5.1f}%"


def build_screen_markup(screen="main", **kw):
    """Minimal, clean inline keyboard layouts — zero clutter, Smart Link removed."""
    if screen == "resume":
        return {
            "inline_keyboard": [
                [
                    {"text": "✅ Yes, Resume", "callback_data": "res:yes"},
                    {"text": "🆕 No, Start Fresh", "callback_data": "res:no"},
                ]
            ]
        }

    if screen == "running":
        paused_flag = bool(kw.get("paused", False))
        pr_btn = (
            {"text": "▶️ Resume", "callback_data": "run:resume"}
            if paused_flag
            else {"text": "⏸️ Pause", "callback_data": "run:pause"}
        )
        return {
            "inline_keyboard": [
                [
                    pr_btn,
                    {"text": "🛑 Full Stop", "callback_data": "run:stop_instant"},
                ],
                [
                    {"text": "🔄 Refresh", "callback_data": "run:status"},
                    {"text": "⚙️ Settings", "callback_data": "nav:settings"},
                ],
            ]
        }

    if screen == "stop_confirm":
        return {
            "inline_keyboard": [
                [
                    {"text": "⏸️ Stop After Hit", "callback_data": "run:stop_soft"},
                    {"text": "🛑 Force Stop", "callback_data": "run:stop_force"},
                ],
                [
                    {"text": "⬅️ Back", "callback_data": "nav:back"},
                ],
            ]
        }

    if screen == "err_recovery":
        eng = kw.get("engine", "playwright")
        row1 = [{"text": "🔁 Continue", "callback_data": "err:continue"}]
        if eng == "playwright":
            row1.append({"text": "⚡ Switch to HTTP", "callback_data": "err:switch_http"})
        return {
            "inline_keyboard": [
                row1,
                [{"text": "⏸️ Pause & Save", "callback_data": "err:stop"}],
            ]
        }

    if screen == "settings":
        st = load_settings()
        eng_lbl = "Playwright" if st["engine"] == "playwright" else "HTTP/TLS"
        disp_lbl = "Headless" if st["pw_headless"] else "Visible"
        sec_lbl = str(st["security_level"]).upper()
        w_lbl = f"{st['workers']} Worker{'s' if st['workers'] > 1 else ''}"
        src_lbl = short_source_badge(st.get("traffic_source", "auto"))
        return {
            "inline_keyboard": [
                [
                    {"text": f"🌐 Engine: {eng_lbl}", "callback_data": "set:engine"},
                    {"text": f"🛡️ Security: {sec_lbl}", "callback_data": "set:security"},
                ],
                [
                    {"text": f"👁️ Display: {disp_lbl}", "callback_data": "set:display"},
                    {"text": f"⚡ Workers: {w_lbl}", "callback_data": "set:workers"},
                ],
                [
                    {"text": f"📱 App Mix: {src_lbl}", "callback_data": "nav:set_social"},
                    {"text": "🌐 Proxies & Net", "callback_data": "nav:net_status"},
                ],
                [
                    {"text": "📊 Live Status & Controls", "callback_data": "nav:app_controls"},
                    {"text": "💻 PC Info", "callback_data": "nav:pc_info"},
                ],
                [
                    {"text": "⚙️ Config Info", "callback_data": "nav:cfg_overview"},
                    {"text": "📜 Logs & Diag", "callback_data": "nav:logs_diag"},
                ],
                [
                    {"text": "🔧 PW Setup", "callback_data": "nav:pw_setup"},
                    {"text": "🔄 Update", "callback_data": "nav:gh_update"},
                ],
                [
                    {"text": "❓ Help", "callback_data": "nav:help_cmds"},
                ],
                [
                    {"text": "⬅️ Main Menu", "callback_data": "nav:main"},
                ],
            ]
        }

    if screen == "pc_info":
        return {
            "inline_keyboard": [
                [
                    {"text": "🔄 Refresh", "callback_data": "dash:refresh_pc"},
                    {"text": "⬅️ Settings", "callback_data": "nav:settings"},
                ],
                [
                    {"text": "🏠 Main Menu", "callback_data": "nav:main"},
                ],
            ]
        }

    if screen == "cfg_overview":
        return {
            "inline_keyboard": [
                [
                    {"text": "🔄 Refresh", "callback_data": "dash:refresh_cfg"},
                    {"text": "⬅️ Settings", "callback_data": "nav:settings"},
                ],
                [
                    {"text": "🏠 Main Menu", "callback_data": "nav:main"},
                ],
            ]
        }

    if screen == "app_controls":
        active_now = bool(kw.get("active", False))
        paused_now = bool(kw.get("paused", False))
        last_cfg = load_last_config()
        rows = []
        if active_now:
            pr_btn = (
                {"text": "▶️ Resume", "callback_data": "run:resume"}
                if paused_now
                else {"text": "⏸️ Pause", "callback_data": "run:pause"}
            )
            rows.append([pr_btn, {"text": "⏹️ Stop", "callback_data": "run:stop_ask"}])
            rows.append([{"text": "📊 Live Monitor", "callback_data": "nav:running"}])
        else:
            if last_cfg:
                rows.append([{"text": f"🔁 Re-run Last ({last_cfg.get('total', 10)} hits)", "callback_data": "ctrl:rerun_ask"}])
        rows.append([
            {"text": "📋 Last Summary", "callback_data": "nav:last_summary"},
            {"text": "🧹 Clear Resume", "callback_data": "ctrl:clear_resume_ask"},
        ])
        rows.append([
            {"text": "🔄 Refresh", "callback_data": "nav:app_controls"},
        ])
        rows.append([
            {"text": "⬅️ Settings", "callback_data": "nav:settings"},
            {"text": "🏠 Main Menu", "callback_data": "nav:main"},
        ])
        return {"inline_keyboard": rows}

    if screen == "ctrl_confirm":
        act_code = kw.get("action", "")
        return {
            "inline_keyboard": [
                [
                    {"text": "✅ Confirm", "callback_data": f"ctrl:exec:{act_code}"},
                    {"text": "❌ Cancel", "callback_data": "nav:app_controls"},
                ],
            ]
        }

    if screen == "logs_diag":
        page_idx = _safe_int(kw.get("page", 0), 0, min_v=0)
        total_pages = max(1, _safe_int(kw.get("total_pages", 1), 1, min_v=1))
        nav_pg = []
        if page_idx > 0:
            nav_pg.append({"text": "◀️ Newer", "callback_data": f"diag:page:{page_idx - 1}"})
        if page_idx + 1 < total_pages:
            nav_pg.append({"text": "Older ▶️", "callback_data": f"diag:page:{page_idx + 1}"})
        rows = []
        if nav_pg:
            rows.append(nav_pg)
        rows.append([
            {"text": "📄 Traffic Log", "callback_data": "diag:send_traffic"},
            {"text": "🛡️ Audit Log", "callback_data": "diag:send_audit"},
        ])
        rows.append([
            {"text": "⬅️ Settings", "callback_data": "nav:settings"},
            {"text": "🏠 Main Menu", "callback_data": "nav:main"},
        ])
        return {"inline_keyboard": rows}

    if screen == "net_status":
        return {
            "inline_keyboard": [
                [
                    {"text": "🩺 Check Proxies", "callback_data": "px:check"},
                    {"text": "📂 Proxy Files", "callback_data": "nav:proxy_mgr"},
                ],
                [
                    {"text": "🔄 Refresh", "callback_data": "dash:refresh_net"},
                    {"text": "⬅️ Settings", "callback_data": "nav:settings"},
                ],
                [
                    {"text": "🏠 Main Menu", "callback_data": "nav:main"},
                ],
            ]
        }

    if screen == "last_summary":
        has_csv = bool(kw.get("has_csv"))
        rows = []
        if has_csv:
            rows.append([{"text": "📥 Download CSV Log", "callback_data": "sum:send_csv"}])
        rows.append([
            {"text": "🔁 Re-run Last", "callback_data": "menu:rerun"},
            {"text": "🏠 Main Menu", "callback_data": "nav:main"},
        ])
        return {"inline_keyboard": rows}

    if screen == "help_cmds":
        return {
            "inline_keyboard": [
                [
                    {"text": "⬅️ Settings", "callback_data": "nav:settings"},
                    {"text": "🏠 Main Menu", "callback_data": "nav:main"},
                ],
            ]
        }

    if screen == "set_social":
        st = load_settings()
        cur = _normalize_source_choice(st.get("traffic_source", "auto"))
        sel_set = set(cur) if isinstance(cur, list) else set()
        def _mark(app):
            return f"✅ {app}" if app in sel_set else app
        return {
            "inline_keyboard": [
                [
                    {"text": "✅ Auto (Priority Mix)" if cur == "auto" else "🎲 Auto (Priority Mix)", "callback_data": "soc:auto"},
                ],
                [
                    {"text": _mark("Facebook"), "callback_data": "soc_tog:Facebook"},
                    {"text": _mark("Instagram"), "callback_data": "soc_tog:Instagram"},
                ],
                [
                    {"text": _mark("TikTok"), "callback_data": "soc_tog:TikTok"},
                    {"text": _mark("Messenger"), "callback_data": "soc_tog:Messenger"},
                ],
                [
                    {"text": _mark("X"), "callback_data": "soc_tog:X"},
                    {"text": _mark("Chrome"), "callback_data": "soc_tog:Chrome"},
                    {"text": _mark("Safari"), "callback_data": "soc_tog:Safari"},
                ],
                [
                    {"text": "⬅️ Settings", "callback_data": "nav:settings"},
                    {"text": "🏠 Main Menu", "callback_data": "nav:main"},
                ],
            ]
        }

    if screen == "gh_update":
        chk_res = kw.get("chk_res") or {}
        rows = [[{"text": "🔍 Check Update", "callback_data": "gh:check"}]]
        if chk_res.get("ok") and chk_res.get("update_available"):
            rows.append([{"text": "⬇️ Update Now", "callback_data": "gh:apply"}])
        rows.append([{"text": "Not Now", "callback_data": "nav:settings"}])
        return {"inline_keyboard": rows}

    if screen == "pw_setup":
        return {
            "inline_keyboard": [
                [
                    {"text": "⬇️ Install Playwright & Chromium", "callback_data": "pw:install"},
                ],
                [
                    {"text": "⬅️ Settings", "callback_data": "nav:settings"},
                    {"text": "🏠 Main Menu", "callback_data": "nav:main"},
                ],
            ]
        }

    if screen == "smart_sub":
        return {
            "inline_keyboard": [
                [
                    {"text": "🌊 Smart Burst", "callback_data": "wiz:start:burst"},
                    {"text": "🕒 Timezone Schedule", "callback_data": "wiz:start:schedule"},
                ],
                [
                    {"text": "⬅️ Main Menu", "callback_data": "nav:main"},
                ],
            ]
        }

    if screen == "proxy_mgr":
        txt_files = scan_termux_txt_files()
        rows = []
        for idx, item in enumerate(txt_files[:8]):
            rel_tag = "proxies/" if os.path.abspath(item["dir"]) == os.path.abspath(PROXIES_DIR) else ""
            rows.append([
                {"text": f"📄 {rel_tag}{item['name']} ({item['size']}B)", "callback_data": f"px:select:{idx}"},
            ])
        rows.append([
            {"text": "🆕 New Paste Batch", "callback_data": "px:new_batch"},
            {"text": "🩺 Check Active", "callback_data": "px:check"},
        ])
        rows.append([
            {"text": "🚫 Direct (No Proxy)", "callback_data": "px:none"},
        ])
        rows.append([
            {"text": "⬅️ Back", "callback_data": "nav:net_status"},
            {"text": "🏠 Main Menu", "callback_data": "nav:main"},
        ])
        return {"inline_keyboard": rows}

    if screen == "proxy_name_prompt":
        def_label = kw.get("default_label", "Default Name")
        return {
            "inline_keyboard": [
                [
                    {"text": f"✅ Use Default ({def_label})", "callback_data": "px:name_default"},
                ],
                [
                    {"text": "➕ Paste More Proxies First", "callback_data": "px:paste_more_hint"},
                ],
                [
                    {"text": "🏠 Main Menu", "callback_data": "nav:main"},
                ],
            ]
        }

    if screen == "proxy_region":
        fname = kw.get("fname", "proxies.txt")
        return {
            "inline_keyboard": [
                [
                    {"text": "✅ Use All Mixed (Random IP)", "callback_data": f"px:apply:{fname}|ALL"},
                ],
                [
                    {"text": "🇺🇸 US Only", "callback_data": f"px:apply:{fname}|US"},
                    {"text": "🇬🇧 UK Only", "callback_data": f"px:apply:{fname}|GB"},
                    {"text": "🇨🇦 CA Only", "callback_data": f"px:apply:{fname}|CA"},
                ],
                [
                    {"text": "🗑️ Delete This File", "callback_data": "px:del_ask"},
                ],
                [
                    {"text": "⬅️ Back", "callback_data": "nav:proxy_mgr"},
                    {"text": "🏠 Main Menu", "callback_data": "nav:main"},
                ],
            ]
        }

    if screen == "proxy_del_confirm":
        return {
            "inline_keyboard": [
                [
                    {"text": "✅ Yes, Delete File", "callback_data": "px:del_yes"},
                    {"text": "❌ Cancel", "callback_data": "px:del_cancel"},
                ]
            ]
        }

    if screen == "profiles":
        profs = load_profiles()
        rows = []
        for idx, p in enumerate(profs[:10]):
            c = p["cfg"]
            m_tag = f"{len(c['funnel_urls'])}-Step" if c.get("funnel_urls") else ("Smart" if isinstance(c.get("pacer"), dict) else "Direct")
            rows.append([
                {"text": f"📌 {p['name'][:20]} • {m_tag} ({c.get('total', 10)}x)", "callback_data": f"prof:open:{idx}"},
            ])
        rows.append([
            {"text": "➕ Create Profile", "callback_data": "prof:new"},
        ])
        rows.append([
            {"text": "⬅️ Main Menu", "callback_data": "nav:main"},
        ])
        return {"inline_keyboard": rows}

    if screen == "profile_detail":
        idx = kw.get("idx", 0)
        return {
            "inline_keyboard": [
                [
                    {"text": "▶️ Run Now", "callback_data": f"prof:run:{idx}"},
                    {"text": "✏️ Edit Profile", "callback_data": f"prof:edit:{idx}"},
                    {"text": "🗑️ Delete", "callback_data": f"prof:del_ask:{idx}"},
                ],
                [
                    {"text": "⬅️ Profiles", "callback_data": "nav:profiles"},
                    {"text": "🏠 Main Menu", "callback_data": "nav:main"},
                ],
            ]
        }

    if screen == "profile_edit_hub":
        idx = _safe_int(kw.get("idx", 0), 0, min_v=0)
        draft = kw.get("draft") or {}
        is_funnel = bool(draft.get("funnel_urls") and len(draft.get("funnel_urls")) >= 2)
        rows = [
            [
                {"text": "🏷️ Name", "callback_data": f"ped:fld:{idx}:name"},
                {"text": "🎯 Mode", "callback_data": f"ped:fld:{idx}:mode"},
            ],
        ]
        if is_funnel:
            f_steps = list(draft.get("funnel_urls") or [])
            step_btns = []
            for s_i in range(len(f_steps)):
                step_btns.append({"text": f"✏️ Step {s_i + 1}", "callback_data": f"ped:step:{idx}:{s_i}"})
                if len(step_btns) == 3:
                    rows.append(step_btns)
                    step_btns = []
            if step_btns:
                rows.append(step_btns)
            rows.append([
                {"text": "➕ Add Step", "callback_data": f"ped:add_step:{idx}"},
                {"text": "⏱ Step Gap", "callback_data": f"ped:fld:{idx}:funnel_gap"},
            ])
        else:
            rows.append([
                {"text": "🔗 Target URL", "callback_data": f"ped:fld:{idx}:url"},
            ])
        rows.extend([
            [
                {"text": "🔢 Total Hits", "callback_data": f"ped:fld:{idx}:total"},
                {"text": "⏱ Delay", "callback_data": f"ped:fld:{idx}:raw_delay"},
            ],
            [
                {"text": "⏳ Dwell Time", "callback_data": f"ped:fld:{idx}:final_dwell"},
                {"text": "⚡ Workers", "callback_data": f"ped:fld:{idx}:workers"},
            ],
            [
                {"text": "🌐 Proxy", "callback_data": f"ped:fld:{idx}:raw_proxy"},
                {"text": "🧭 Referer", "callback_data": f"ped:fld:{idx}:raw_ref"},
            ],
            [
                {"text": "💾 Save Changes", "callback_data": f"ped:save:{idx}"},
                {"text": "▶️ Save & Run", "callback_data": f"ped:save_run:{idx}"},
            ],
            [
                {"text": "❌ Discard", "callback_data": f"prof:open:{idx}"},
                {"text": "🏠 Main Menu", "callback_data": "nav:main"},
            ],
        ])
        return {"inline_keyboard": rows}

    if screen == "profile_edit_field":
        idx = _safe_int(kw.get("idx", 0), 0, min_v=0)
        field = str(kw.get("field") or "")
        rows = []
        if field == "mode":
            rows.extend([
                [
                    {"text": "🎯 Direct URL", "callback_data": f"ped:set:{idx}:mode:direct"},
                    {"text": "🔀 Multi-Step Funnel", "callback_data": f"ped:set:{idx}:mode:funnel"},
                ],
                [
                    {"text": "🌊 Smart Burst", "callback_data": f"ped:set:{idx}:mode:burst"},
                    {"text": "🕒 Timezone Schedule", "callback_data": f"ped:set:{idx}:mode:schedule"},
                ],
            ])
        elif field == "workers":
            rows.append([
                {"text": "1️⃣ 1 Worker (Safe)", "callback_data": f"ped:set:{idx}:workers:1"},
                {"text": "2️⃣ 2 Parallel Workers", "callback_data": f"ped:set:{idx}:workers:2"},
            ])
        elif field == "total":
            rows.append([
                {"text": "10", "callback_data": f"ped:set:{idx}:total:10"},
                {"text": "25", "callback_data": f"ped:set:{idx}:total:25"},
                {"text": "50", "callback_data": f"ped:set:{idx}:total:50"},
                {"text": "100", "callback_data": f"ped:set:{idx}:total:100"},
            ])
        elif field == "raw_delay":
            rows.append([
                {"text": "1-5s", "callback_data": f"ped:set:{idx}:raw_delay:1-5"},
                {"text": "1-10s", "callback_data": f"ped:set:{idx}:raw_delay:1-10"},
                {"text": "3-12s", "callback_data": f"ped:set:{idx}:raw_delay:3-12"},
                {"text": "0s", "callback_data": f"ped:set:{idx}:raw_delay:0"},
            ])
        elif field == "final_dwell":
            rows.append([
                {"text": "3-6s", "callback_data": f"ped:set:{idx}:final_dwell:3-6"},
                {"text": "5-12s", "callback_data": f"ped:set:{idx}:final_dwell:5-12"},
                {"text": "10-20s", "callback_data": f"ped:set:{idx}:final_dwell:10-20"},
                {"text": "0s", "callback_data": f"ped:set:{idx}:final_dwell:0"},
            ])
        elif field == "funnel_gap":
            rows.append([
                {"text": "1-3s (Fast)", "callback_data": f"ped:set:{idx}:funnel_gap:1-3"},
                {"text": "2-5s (Default)", "callback_data": f"ped:set:{idx}:funnel_gap:2-5"},
                {"text": "4-8s (Slow)", "callback_data": f"ped:set:{idx}:funnel_gap:4-8"},
            ])
        elif field == "raw_ref":
            rows.append([
                {"text": "🤖 Auto Social Referer", "callback_data": f"ped:set:{idx}:raw_ref:auto"},
            ])
        elif field == "raw_proxy":
            saved_files = scan_termux_txt_files()
            for item in saved_files[:6]:
                rel_p = os.path.relpath(item["path"], BASE_DIR).replace("\\", "/")
                rows.append([{"text": f"📄 Saved: {rel_p[:30]}", "callback_data": f"ped:set:{idx}:raw_proxy:{rel_p}"}])
            rows.append([{"text": "🚫 Direct (No Proxy)", "callback_data": f"ped:set:{idx}:raw_proxy:none"}])
        elif field == "step_item":
            s_idx = _safe_int(kw.get("step_idx", 0), 0, min_v=0)
            if s_idx > 0:
                rows.append([{"text": "🤖 Auto Link", "callback_data": f"ped:set_step:{idx}:{s_idx}:auto"}])
            draft = kw.get("draft") or {}
            f_list = list(draft.get("funnel_urls") or [])
            if s_idx > 0 and len(f_list) > 2:
                rows.append([{"text": f"🗑️ Remove Step {s_idx + 1}", "callback_data": f"ped:del_step:{idx}:{s_idx}"}])

        rows.append([
            {"text": "💾 Save Profile Now", "callback_data": f"ped:save:{idx}"},
            {"text": "⬅️ Back to Editor", "callback_data": f"ped:hub:{idx}"},
        ])
        return {"inline_keyboard": rows}

    if screen == "profile_del_confirm":
        idx = kw.get("idx", 0)
        return {
            "inline_keyboard": [
                [
                    {"text": "✅ Yes, Delete", "callback_data": f"prof:del_yes:{idx}"},
                    {"text": "❌ Cancel", "callback_data": f"prof:open:{idx}"},
                ]
            ]
        }

    # Clean Main Menu: when idle, Live Status moves into Settings; when running, Live Status stays accessible
    profs = load_profiles()
    last_cfg = load_last_config()
    is_run_now = bool(kw.get("active", False))
    rows = []
    if is_run_now:
        rows.append([
            {"text": "📊 Live Status", "callback_data": "nav:running_or_status"},
            {"text": "🎯 Direct URL", "callback_data": "wiz:start:direct"},
        ])
        rows.append([
            {"text": "🔀 Custom Funnel", "callback_data": "wiz:start:funnel"},
            {"text": "⚡ Smart Mode", "callback_data": "nav:smart_sub"},
        ])
        rows.append([
            {"text": f"📂 Profiles ({len(profs)})", "callback_data": "nav:profiles"},
            {"text": "⚙️ Settings", "callback_data": "nav:settings"},
        ])
    else:
        rows.append([
            {"text": "🎯 Direct URL", "callback_data": "wiz:start:direct"},
            {"text": "🔀 Custom Funnel", "callback_data": "wiz:start:funnel"},
        ])
        rows.append([
            {"text": "⚡ Smart Mode", "callback_data": "nav:smart_sub"},
            {"text": f"📂 Profiles ({len(profs)})", "callback_data": "nav:profiles"},
        ])
        rows.append([
            {"text": "⚙️ Settings", "callback_data": "nav:settings"},
        ])
    if last_cfg:
        rows.append([
            {"text": f"🔁 Re-run ({last_cfg.get('total', 10)} hits)", "callback_data": "menu:rerun"},
            {"text": "📋 Last Summary", "callback_data": "nav:last_summary"},
        ])
    elif kw.get("has_summary"):
        rows.append([{"text": "📋 Last Summary", "callback_data": "nav:last_summary"}])
    return {"inline_keyboard": rows}


def _explain_error_simple(err_msg):
    """Translates technical browser/network errors into clear, easy-to-understand Bengali + short reason."""
    s = str(err_msg or "").strip()
    low = s.lower()
    if not s or s in ("OK", "200"):
        return ""
    if "timeout" in low:
        return "পেজ বা বাটন লোড হতে নির্ধারিত সময়ের বেশি লেগেছে (Timeout) — ইন্টারনেট বা প্রক্সি স্লো হতে পারে।"
    if "proxy" in low or "socks" in low or "tunnel" in low or "err_proxy" in low:
        return "প্রক্সি সংযোগে সমস্যা হয়েছে (Proxy/SOCKS ত্রুটি) — প্রক্সি লাইভ আছে কি না চেক করুন।"
    if "net::err_name_not_resolved" in low or "dns" in low or "getaddrinfo" in low:
        return "ডোমেইন বা DNS খুঁজে পাওয়া যায়নি — লিংক বা ইন্টারনেট কানেকশন যাচাই করুন।"
    if "refused" in low or "reset" in low or "unreachable" in low:
        return "সার্ভার কানেকশন আটকে দিয়েছে বা রিজেক্ট করেছে।"
    if "text not found" in low or "button" in low:
        return "নির্দিষ্ট বাটন বা টেক্সট পেজে দৃশ্যমান অবস্থায় পাওয়া যায়নি।"
    if "no link" in low:
        return "পরবর্তী অটো-লিংক খুঁজে পাওয়া যায়নি।"
    return f"সমস্যা: {s[:90]}"


class TelegramLiveTracker:
    """Unified live progress bridge that updates the single Telegram Control Panel directly during runs."""

    def __init__(self, mode_label, engine_label, proxy_label, total):
        self.mode_label = mode_label
        self.engine_label = engine_label
        self.proxy_label = proxy_label
        self.total = max(1, int(total))
        self.last_update_ts = 0.0
        self.start_ts = time.perf_counter()

    def start(self, start_done=0, ok_count=0, fail_count=0):
        _REMOTE_CTRL.update_runtime_snapshot(
            active=True,
            mode=self.mode_label,
            engine=self.engine_label,
            proxy_label=self.proxy_label,
            done=start_done,
            total=self.total,
            ok=ok_count,
            fail=fail_count,
            elapsed_str="0.0s",
            status_text="Initializing session...",
            last_info="",
        )
        _REMOTE_CTRL.ensure_control_panel()
        self.last_update_ts = time.perf_counter()

    def update(self, done, ok_count, fail_count, state_line, last_info="", force=False):
        now = time.perf_counter()
        if not force and (now - self.last_update_ts) < 3.0:
            return
        self.last_update_ts = now
        elapsed = _fmt_time(now - self.start_ts).strip()
        upd = {
            "active": True,
            "done": done,
            "total": self.total,
            "ok": ok_count,
            "fail": fail_count,
            "elapsed_str": elapsed,
            "status_text": state_line,
        }
        if last_info:
            upd["last_info"] = last_info
        _REMOTE_CTRL.update_runtime_snapshot(**upd)
        _REMOTE_CTRL.ensure_control_panel()

    def finish(self, done, ok_count, fail_count, avg_ms=0.0, summary_data=None):
        elapsed = _fmt_time(time.perf_counter() - self.start_ts).strip()
        rate = round((ok_count * 100.0 / done), 1) if done else 0.0
        sdata = dict(summary_data or {})
        if not sdata.get("duration_str"):
            sdata["duration_str"] = elapsed
        sdata.setdefault("mode", self.mode_label)
        sdata.setdefault("engine", self.engine_label)
        sdata.setdefault("proxy", self.proxy_label)
        sdata.setdefault("ok_count", ok_count)
        sdata.setdefault("fail_count", fail_count)
        sdata.setdefault("total_done", done)
        sdata.setdefault("rate", rate)
        sdata.setdefault("avg_ms", avg_ms)
        _REMOTE_CTRL.record_last_run_summary(sdata)
        _REMOTE_CTRL.update_runtime_snapshot(
            active=False,
            done=done,
            total=self.total,
            ok=ok_count,
            fail=fail_count,
            elapsed_str=elapsed,
            status_text=f"Completed: {ok_count}/{done} OK ({rate}% | Avg {avg_ms}ms | {sdata['duration_str']})",
            last_summary=sdata,
        )
        _REMOTE_CTRL.send_run_summary_report(sdata)
        _REMOTE_CTRL.ensure_control_panel(force_refresh=True)


class TelegramRemoteController:
    """
    Full Native Telegram Bot Controller:
    - Single clean interactive panel with modern Telegram icons & Back buttons.
    - Persists `update_id` offset on disk so stale clicks never replay across restarts.
    - Complete step-by-step interactive wizards for Direct, Multi-Step Funnel, Smart Burst,
      Timezone Schedule, Profile Create/Edit/Delete, Proxy Upload & Region Filter, and Error Recovery.
    - Never gets stuck when sending URLs or text inputs: always edits/sends the next step immediately.
    """

    def __init__(self):
        self.tg = load_telegram_config()
        self.enabled = bool(self.tg)
        self._lock = threading.Lock()
        self._render_lock = threading.Lock()
        self._stop_ev = threading.Event()
        self._force_stop_ev = threading.Event()
        self._pause_ev = threading.Event()
        self._thread = None
        self._panel_msg_id, self._tracked_msg_ids = _load_saved_tg_panel_state()
        self._cleaned_on_exit = False
        self._seen_cq_ids = set()
        self._last_render_sig = ""
        self._offset = _load_saved_tg_offset()
        self._screen = "main"
        self._screen_kw = {}
        self._nav_history = []
        self._rate_limit_ts = {}
        self._cached_pc_info = None
        self._cached_pc_ts = 0.0
        self._resume_decision = None
        self._err_recovery_choice = None
        self._pending_yes = False
        self._pending_launch_cfg = None
        self._wizard = None
        self._scanned_proxies_cache = []
        self._active_proxy_spec = find_default_proxy_file()
        self._last_pasted_proxy_file = ""
        self._last_pasted_proxy_ts = 0.0
        self._pending_proxy_rename = None
        self._selected_proxy_file = ""
        self._last_summary_data = self._load_saved_last_summary()
        self._pending_updates = {
            "pw_headless": None,
            "deferred_pw_headless": None,
            "traffic_source": None,
            "security_level": None,
            "workers": None,
            "raw_delay": None,
            "stop_requested": False,
        }
        st_init = load_settings()
        last_init = load_last_config() or {}
        if last_init.get("raw_proxy") and last_init.get("raw_proxy") != "none":
            self._active_proxy_spec = str(last_init["raw_proxy"])
        self._runtime_snapshot = {
            "active": False,
            "mode": "IDLE",
            "engine": st_init.get("engine", "playwright"),
            "proxy_label": self._active_proxy_spec,
            "pw_headless": bool(st_init.get("pw_headless", True)),
            "security_level": st_init.get("security_level", "medium"),
            "traffic_source": st_init.get("traffic_source", "auto"),
            "workers": 2 if _safe_int(st_init.get("workers", 1), 1, min_v=1, max_v=2) >= 2 else 1,
            "raw_delay": str(last_init.get("raw_delay", DEFAULT_DELAY)),
            "done": 0,
            "total": 0,
            "ok": 0,
            "fail": 0,
            "elapsed_str": "0.0s",
            "status_text": "Ready",
            "last_info": "",
        }

    def _summary_cache_path(self):
        return os.path.join(BASE_DIR, "last_run_summary.json")

    def _load_saved_last_summary(self):
        try:
            fp = self._summary_cache_path()
            if os.path.isfile(fp):
                with open(fp, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception:
            pass
        return None

    def record_last_run_summary(self, summary_data):
        if not isinstance(summary_data, dict):
            return
        with self._lock:
            self._last_summary_data = dict(summary_data)
            self._runtime_snapshot["last_summary"] = dict(summary_data)
        try:
            with open(self._summary_cache_path(), "w", encoding="utf-8") as f:
                json.dump(summary_data, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

    def format_summary_html(self, sdata, title="📊 <b>SESSION SUMMARY REPORT</b>"):
        if not isinstance(sdata, dict) or not sdata:
            return "📊 <b>Session Summary</b>\n<i>No completed session summary available yet.</i>"
        ok_n = int(sdata.get("ok_count", 0))
        err_n = int(sdata.get("fail_count", 0))
        tot_n = int(sdata.get("total_done", ok_n + err_n))
        rate = sdata.get("rate", round((ok_n * 100.0 / tot_n), 1) if tot_n else 0.0)
        dur = sdata.get("duration_str", "0.0s")
        avg_ms = sdata.get("avg_ms", 0.0)
        min_ms = sdata.get("min_ms", 0.0)
        max_ms = sdata.get("max_ms", 0.0)
        ios_n = int(sdata.get("ios_count", 0))
        and_n = int(sdata.get("android_count", 0))
        desk_n = int(sdata.get("desktop_count", 0))
        mode_lbl = str(sdata.get("mode", "")).strip()
        eng_lbl = str(sdata.get("engine", "")).strip()

        lines = [title]
        if mode_lbl or eng_lbl:
            hdr_bits = [b for b in (mode_lbl, eng_lbl) if b]
            lines.append(f"⚙️ <code>{_tg_esc(' | '.join(hdr_bits))}</code>")
        lines.extend([
            f"✅ <b>OK:</b> <code>{ok_n}</code>  |  ❌ <b>ERR:</b> <code>{err_n}</code>  |  📈 <b>Rate:</b> <code>{rate}%</code>",
            f"⏱ <b>Duration:</b> <code>{_tg_esc(dur)}</code>  |  🔢 <b>Total:</b> <code>{tot_n}</code>",
            f"⚡ <b>Latency:</b> avg <code>{avg_ms}ms</code> (<code>{min_ms}-{max_ms}ms</code>)",
        ])
        dev_parts = [f"iOS {ios_n}", f"Android {and_n}"]
        if desk_n > 0:
            dev_parts.append(f"Desktop {desk_n}")
        lines.append(f"📱 <b>Devices:</b> <code>{_tg_esc(' | '.join(dev_parts))}</code>")

        statuses = sdata.get("statuses") or {}
        if statuses:
            st_str = ", ".join(f"{k}:{v}" for k, v in sorted(statuses.items(), key=lambda x: -x[1])[:5])
            lines.append(f"📡 <b>Statuses:</b> <code>{_tg_esc(st_str)}</code>")

        countries = sdata.get("countries") or {}
        if countries:
            cc_str = ", ".join(f"{k}:{v}" for k, v in sorted(countries.items(), key=lambda x: -x[1])[:8])
            lines.append(f"🌍 <b>Countries:</b> <code>{_tg_esc(cc_str)}</code>")

        app_hits = sdata.get("app_hits") or {}
        if app_hits:
            lines.append("\n📲 <b>Traffic Sources:</b>")
            for k, v in sorted(app_hits.items(), key=lambda x: -x[1]):
                pct = round((v * 100.0 / tot_n), 1) if tot_n else 0.0
                lines.append(f"  • <b>{_tg_esc(k)}:</b> <code>{v}</code> ({pct}%)")

        url_hits = sdata.get("url_hits") or {}
        if url_hits:
            lines.append("\n🎯 <b>Hits Per Target:</b>")
            for u, c in list(url_hits.items())[:8]:
                lines.append(f"  • <code>{_tg_esc(short_url(u, 44))}</code> (<b>{c}</b>)")
            if len(url_hits) > 8:
                lines.append(f"  <i>... +{len(url_hits) - 8} more targets</i>")

        csv_name = sdata.get("csv_filename") or ""
        if csv_name:
            lines.append(f"\n📄 <b>CSV Log:</b> <code>{_tg_esc(csv_name)}</code>")
        return "\n".join(lines)

    def send_run_summary_report(self, sdata):
        if not self.enabled or not self.tg or not isinstance(sdata, dict):
            return
        try:
            msg_txt = self.format_summary_html(sdata, title="🏁 <b>SESSION COMPLETED — SUMMARY REPORT</b>")
            kb_rows = []
            csv_path = sdata.get("csv_path") or ""
            if csv_path and os.path.isfile(csv_path):
                kb_rows.append([{"text": "📥 Download CSV Log", "callback_data": "sum:send_csv"}])
            kb_rows.append([
                {"text": "🔁 Re-run Campaign", "callback_data": "menu:rerun"},
                {"text": "🏠 Main Menu", "callback_data": "nav:main"},
            ])
            send_telegram_message(
                self.tg["bot_token"],
                self.tg["chat_id"],
                msg_txt,
                reply_markup={"inline_keyboard": kb_rows},
            )
        except Exception:
            pass

    def update_runtime_snapshot(self, **kwargs):
        with self._lock:
            self._runtime_snapshot.update(kwargs)

    def clear_force_stop(self):
        self._force_stop_ev.clear()
        self._pause_ev.clear()

    def is_force_stopped(self):
        return self._force_stop_ev.is_set()

    def pause(self):
        """Pauses the live session immediately and refreshes the Telegram control panel."""
        self._pause_ev.set()
        with self._lock:
            self._runtime_snapshot["paused"] = True
            self._runtime_snapshot["status_text"] = "Paused — tap Resume to continue"
        self.render_screen(force_new=True)

    def resume(self):
        """Resumes a paused live session and refreshes the Telegram control panel."""
        self._pause_ev.clear()
        with self._lock:
            self._runtime_snapshot["paused"] = False
            self._runtime_snapshot["status_text"] = "Resumed — running session"
        self.render_screen(force_new=True)

    def is_paused(self):
        return self._pause_ev.is_set()

    def wait_if_paused(self, label="Paused"):
        """Blocks cleanly while paused (low CPU Event.wait); returns True if stopped while paused."""
        announced = False
        while self._pause_ev.is_set():
            if not announced:
                announced = True
                with _UI_LOCK:
                    print(f"\n  {C.YELLOW}[PAUSED]{C.RESET} {label} — tap Resume in Telegram to continue.", flush=True)
            if _check_user_stop(self._stop_ev):
                return True
            self._pause_ev.wait(timeout=0.25)
        return False

    def set_resume_prompt_active(self, done_n, total_n):
        with self._lock:
            self._resume_decision = None
            self._screen = "resume"
            self._screen_kw = {"done": done_n, "total": total_n}
        self.render_screen(force_new=True)

    def consume_resume_decision(self):
        with self._lock:
            dec = self._resume_decision
            self._resume_decision = None
            return dec

    def set_error_recovery_active(self, engine, err_count):
        with self._lock:
            self._err_recovery_choice = None
            self._screen = "err_recovery"
            self._screen_kw = {"engine": engine, "err_count": err_count}
        self.render_screen(force_new=True)

    def consume_error_recovery_choice(self):
        with self._lock:
            ch = self._err_recovery_choice
            self._err_recovery_choice = None
            return ch

    def consume_next_session_overrides(self):
        with self._lock:
            out = {}
            if self._pending_updates.get("deferred_pw_headless") is not None:
                out["pw_headless"] = self._pending_updates["deferred_pw_headless"]
                self._pending_updates["deferred_pw_headless"] = None
            for k in ("pw_headless", "traffic_source", "security_level", "workers", "raw_delay"):
                if k not in out and self._pending_updates[k] is not None:
                    out[k] = self._pending_updates[k]
                    self._pending_updates[k] = None
            if self._pending_updates["stop_requested"]:
                out["stop_requested"] = True
                self._pending_updates["stop_requested"] = False
            return out

    def queue_launch_cfg(self, cfg):
        with self._lock:
            self._pending_launch_cfg = _normalize_profile_cfg(cfg)

    def consume_launch_cfg(self):
        with self._lock:
            c = self._pending_launch_cfg
            self._pending_launch_cfg = None
            return c

    def consume_run_last_request(self):
        return self.consume_launch_cfg()

    def has_pending_stop(self):
        with self._lock:
            return bool(self._pending_updates["stop_requested"]) or self._force_stop_ev.is_set()

    def consume_yes_signal(self):
        with self._lock:
            val = self._pending_yes
            self._pending_yes = False
            return val

    def _check_rate_limit(self, actor_id, min_interval=0.35):
        now = time.perf_counter()
        with self._lock:
            last = self._rate_limit_ts.get(str(actor_id), 0.0)
            if (now - last) < min_interval:
                return False
            self._rate_limit_ts[str(actor_id)] = now
            return True

    def _goto_screen(self, next_screen, **kw):
        with self._lock:
            if self._screen and self._screen != next_screen:
                self._nav_history.append((self._screen, dict(self._screen_kw)))
                if len(self._nav_history) > 15:
                    self._nav_history.pop(0)
            self._screen = next_screen
            self._screen_kw = dict(kw)
            self._last_render_sig = ""

    def _go_back_screen(self):
        with self._lock:
            self._wizard = None
            if self._nav_history:
                prev_scr, prev_kw = self._nav_history.pop()
                self._screen = prev_scr
                self._screen_kw = prev_kw
            else:
                self._screen = "running" if self._runtime_snapshot.get("active") else "main"
                self._screen_kw = {}
            self._last_render_sig = ""

    def _build_screen_text(self):
        with self._lock:
            scr = self._screen
            kw = dict(self._screen_kw)
            snap = dict(self._runtime_snapshot)
            wiz = dict(self._wizard) if self._wizard else None
            px_cur = self._active_proxy_spec

        st = load_settings()
        env_name = "Termux" if _is_termux_env() else "Desktop PC"
        eng_str = f"Playwright ({'Headless' if st['pw_headless'] else 'Visible'} • {st['security_level'].upper()})" if st["engine"] == "playwright" else "HTTP / TLS-JA3"
        src_b = short_source_badge(st.get("traffic_source", "auto"))

        if scr == "resume":
            return (
                "🔄 <b>Incomplete Session Detected</b>\n"
                f"📊 Progress: <b>{kw.get('done', 0)}/{kw.get('total', 0)}</b> hits completed.\n\n"
                "Would you like to resume this session?"
            )

        if scr == "running":
            paused_now = self.is_paused()
            bar = _render_progress_bar_tg(snap.get("done", 0), snap.get("total", 1))
            hdr_title = (
                f"⏸️ <b>PAUSED — {snap.get('done', 0)}/{snap.get('total', 0)}</b> ({_tg_esc(snap.get('mode', 'RUNNING'))})"
                if paused_now
                else f"🚀 <b>LIVE MONITOR — {_tg_esc(snap.get('mode', 'RUNNING'))}</b>"
            )
            lines = [
                hdr_title,
                f"⚙️ <b>Engine:</b> <code>{_tg_esc(eng_str)}</code>",
                f"🌐 <b>Proxy:</b> <code>{_tg_esc(snap.get('proxy_label', px_cur))}</code>",
                "",
                f"📊 <code>{bar}</code> (<b>{snap.get('done', 0)}/{snap.get('total', 0)}</b>)",
                f"✅ <b>Success:</b> {snap.get('ok', 0)}   ❌ <b>Failed:</b> {snap.get('fail', 0)}   ⏱ <b>Time:</b> {snap.get('elapsed_str', '0.0s')}",
                f"📡 <b>Status:</b> <code>{_tg_esc(snap.get('status_text', 'Running...'))}</code>",
            ]
            step_d = snap.get("step_detail") or ""
            if step_d:
                lines.append(f"🪜 <b>Current Step:</b> <code>{_tg_esc(step_d[:75])}</code>")
            if snap.get("last_info"):
                lines.append(f"🔎 <b>Last Hit:</b> {_tg_esc(snap['last_info'])}")
            if snap.get("last_error_bn"):
                lines.append(f"⚠️ <b>কারণ:</b> {_tg_esc(snap['last_error_bn'])}")
            return "\n".join(lines)

        if scr == "stop_confirm":
            return (
                "⏸️ <b>Stop Active Session?</b>\n"
                f"📊 Current Progress: <b>{snap.get('done', 0)}/{snap.get('total', 0)}</b> (auto-saved).\n\n"
                "Select stop behavior:"
            )

        if scr == "err_recovery":
            return (
                f"⚠️ <b>{kw.get('err_count', 5)} Consecutive Errors Detected</b>\n"
                "Choose recovery action:"
            )

        if scr == "settings":
            return (
                f"⚙️ <b>Bot Settings ({env_name})</b>\n"
                f"• 🌐 <b>Engine:</b> <code>{st['engine'].upper()}</code>\n"
                f"• 🛡️ <b>Security Tier:</b> <code>{st['security_level'].upper()}</code>\n"
                f"• 👁️ <b>Display:</b> <code>{'Headless' if st['pw_headless'] else 'Visible'}</code>\n"
                f"• ⚡ <b>Parallel Workers:</b> <code>{st['workers']}</code> (max 2)\n"
                f"• 📱 <b>Social App Mix:</b> <code>{_tg_esc(format_source_choice(st.get('traffic_source', 'auto')))}</code>\n\n"
                "<i>Changes apply cleanly from the next session:</i>"
            )

        if scr == "set_social":
            return (
                "📱 <b>Social Browser / App Mix</b>\n"
                f"Active: <code>{_tg_esc(format_source_choice(st.get('traffic_source', 'auto')))}</code>\n\n"
                "Tap apps to toggle or select Auto:"
            )

        if scr == "gh_update":
            chk_res = kw.get("chk_res") or {}
            if not chk_res:
                return (
                    "🔄 <b>Update</b>\\n"
                    f"Current version: <code>{_tg_esc(SCRIPT_VERSION)}</code>\\n\\n"
                    "চেক আপডেট চাপলে নতুন version ও পরিবর্তনের তালিকা দেখাবে।"
                )
            if not chk_res.get("ok"):
                return (
                    "🔄 <b>Update</b>\\n"
                    f"Current version: <code>{_tg_esc(SCRIPT_VERSION)}</code>\\n"
                    f"⚠️ {_tg_esc(chk_res.get('message', 'Update check failed.'))}"
                )
            remote_ver = chk_res.get("remote_version", "-")
            if not chk_res.get("update_available"):
                return (
                    "🔄 <b>Update</b>\\n"
                    f"✅ You are up to date.\\n"
                    f"Current version: <code>{_tg_esc(SCRIPT_VERSION)}</code>\\n"
                    f"Latest version: <code>{_tg_esc(remote_ver)}</code>"
                )
            changes = chk_res.get("changelog") or []
            change_text = "\\n".join(f"• {_tg_esc(x)}" for x in changes[:12]) or "• Improvements and fixes"
            return (
                "🆕 <b>New Update Available</b>\\n"
                f"Current version: <code>{_tg_esc(SCRIPT_VERSION)}</code>\\n"
                f"New version: <code>{_tg_esc(remote_ver)}</code>\\n\\n"
                "<b>What's changed:</b>\\n" + change_text + "\\n\\n"
                "Update করতে নিচের <b>Update Now</b> চাপুন।"
            )

        if scr == "pw_setup":
            lib_ok, br_ok, st_msg = get_playwright_status()
            diag_extra = ""
            if DEVICE_PROFILES_MODULE_AVAILABLE:
                try:
                    diag = _dp_build_diag_summary()
                    cats = diag.get("catalog_counts") or {}
                    hf = diag.get("host_fonts") or {}
                    sample_rows = []
                    for sp in (diag.get("samples") or [])[:3]:
                        v_ic = "✅" if sp.get("validation", {}).get("valid") else "⚠️"
                        fc = sp.get("font_consistency") or {}
                        sample_rows.append(
                            f"  {v_ic} <b>{_tg_esc(sp.get('device_name', ''))}:</b> "
                            f"CSS <code>{sp.get('viewport_width')}x{sp.get('viewport_height')}</code> | "
                            f"Scr <code>{sp.get('screen_width')}x{sp.get('screen_height')}</code> @<code>{sp.get('device_scale_factor')}x</code> | "
                            f"Font: <code>{_tg_esc(fc.get('effective_host_fallback', 'sans-serif'))}</code>"
                        )
                    diag_extra = (
                        "\n\n📐 <b>Display & Font Diagnostics</b>\n"
                        f"• 📱 <b>Profiles Validated:</b> <code>{diag.get('valid_profiles', 0)}/{diag.get('total_profiles', 0)}</code> "
                        f"(iOS:{cats.get('ios', 0)} | And:{cats.get('android', 0)} | Desk:{cats.get('desktop', 0)})\n"
                        f"• 🔤 <b>Host Fonts ({_tg_esc(hf.get('host_os', '?'))}):</b> <code>{hf.get('count', 0)}</code> detected ({_tg_esc(hf.get('method', ''))})\n"
                        + "\n".join(sample_rows)
                        + "\n• 🧭 <b>Emulation Scope:</b> Viewport/Screen/DPR/UA emulated; font binaries & GPU raster host-dependent; non-Blink WebKit unsupported."
                    )
                except Exception:
                    diag_extra = ""
            return (
                "🔧 <b>Playwright & Display Diagnostics</b>\n"
                f"• 📦 <b>Playwright Library:</b> {'✅ Installed' if lib_ok else '❌ Missing'}\n"
                f"• 🌐 <b>Chromium Browser:</b> {'✅ Ready' if br_ok else '❌ Missing'}\n"
                f"• 🕵️ <b>Stealth Plugin:</b> {'✅ Ready' if STEALTH_AVAILABLE else '⚠️ Optional'}\n"
                f"• 📡 <b>Status:</b> <code>{_tg_esc(st_msg)}</code>"
                f"{diag_extra}"
            )

        if scr == "smart_sub":
            return (
                "⚡ <b>Smart Pacing Mode</b>\n"
                "• 🌊 <b>Smart Burst:</b> Wave bursts + intra-gaps + cooldown breaks\n"
                "• 🕒 <b>Timezone Schedule:</b> Day/Night organic country pacing\n\n"
                "Choose pacing style:"
            )

        if scr == "proxy_mgr":
            entries_now = parse_proxy_entries_with_meta(px_cur)
            cc_map = {}
            for e in entries_now:
                c_code = e.get("country") or "MIX"
                cc_map[c_code] = cc_map.get(c_code, 0) + 1
            mix_str = ", ".join(f"{k}:{v}" for k, v in sorted(cc_map.items(), key=lambda x: -x[1])[:6]) if cc_map else "None"
            return (
                "🌐 <b>Smart Proxy Manager</b>\n"
                f"• 🔌 <b>Active Pool:</b> <code>{_tg_esc(px_cur)}</code> (<b>{len(entries_now)}</b> proxies)\n"
                f"• 🌍 <b>Country Mix:</b> <code>{_tg_esc(mix_str)}</code>\n\n"
                "📋 <b>Easy Setup:</b> Paste 1 or 1000+ proxies directly in this chat (or send a <code>.txt</code> file) — bot auto-saves into <code>proxies/</code> and rotates randomly!"
            )

        if scr == "proxy_name_prompt":
            saved_rel = kw.get("saved_rel", "")
            tot_n = kw.get("tot_n", 0)
            cc_sum = kw.get("cc_sum", "MIX")
            in_wiz_flag = bool(kw.get("in_wizard", False))
            next_hint = "After naming, setup will automatically move to Referer." if in_wiz_flag else "File will be saved in <code>proxies/</code> and set as active."
            return (
                "📝 <b>Name Your Proxy File</b>\n"
                f"• 📦 <b>Proxies Ready:</b> <b>{tot_n}</b> (<code>{_tg_esc(cc_sum)}</code>)\n"
                f"• 📄 <b>Current Default:</b> <code>{_tg_esc(os.path.basename(saved_rel))}</code>\n\n"
                "✍️ <b>Send a custom file name in chat right now</b> (e.g. <code>Indonesia.id proxies</code> or <code>USA_100</code>),\n"
                "or tap <b>Use Default</b> below.\n"
                f"<i>({next_hint})</i>"
            )

        if scr == "proxy_region":
            fname = kw.get("fname", "proxies.txt")
            entries_f = parse_proxy_entries_with_meta(fname)
            return (
                f"🌐 <b>Proxy File: <code>{_tg_esc(fname)}</code></b> ({len(entries_f)} proxies)\n"
                "Choose <b>Use All Mixed</b> to rotate all countries randomly, filter one country, or tap <b>🗑️ Delete This File</b>:"
            )

        if scr == "proxy_del_confirm":
            fname = kw.get("fname", "")
            return (
                f"🗑️ <b>Delete Proxy File?</b>\n"
                f"• 📄 <b>File:</b> <code>{_tg_esc(fname)}</code>\n\n"
                "This will permanently remove the file from disk."
            )

        if scr == "profiles":
            profs = load_profiles()
            if not profs:
                return "📂 <b>Saved Profiles</b>\nNo presets saved yet. Tap <b>➕ Create Profile</b> below."
            return f"📂 <b>Saved Profiles ({len(profs)})</b>\nTap a profile to inspect, run, edit, or delete:"

        if scr == "profile_detail":
            profs = load_profiles()
            idx = kw.get("idx", 0)
            if 0 <= idx < len(profs):
                p = profs[idx]
                c = p["cfg"]
                if c.get("funnel_urls") and len(c.get("funnel_urls")) >= 2:
                    m_tag = f"Multi-Step Funnel ({len(c['funnel_urls'])} Steps)"
                elif isinstance(c.get("pacer"), dict):
                    p_t = str(c["pacer"].get("type", "burst")).upper()
                    m_tag = f"Smart Mode ({p_t})"
                else:
                    m_tag = "Direct URL"
                steps_detail = ""
                if c.get("funnel_urls") and len(c.get("funnel_urls")) >= 2:
                    s_lines = []
                    for i_s, st_v in enumerate(c["funnel_urls"], 1):
                        clean_sv = str(st_v).replace("click:", "", 1) if str(st_v).lower().startswith("click:") else str(st_v)
                        kind_s = "URL" if i_s == 1 or clean_sv.startswith(("http://", "https://")) else ("Auto" if clean_sv.lower() == "auto" else "Click")
                        s_lines.append(f"  {i_s}. [{kind_s}] <code>{_tg_esc(clean_sv)}</code>")
                    steps_detail = "\n🔀 <b>Funnel Steps:</b>\n" + "\n".join(s_lines)
                return (
                    f"📌 <b>{_tg_esc(p['name'])}</b>\n"
                    f"• 🎯 <b>Mode:</b> <code>{_tg_esc(m_tag)}</code>\n"
                    f"• 🔗 <b>Target:</b> <code>{_tg_esc((c.get('urls') or [''])[0])}</code>\n"
                    f"• 🔢 <b>Hits:</b> <code>{c.get('total', 10)}</code> | ⏱ <b>Delay:</b> <code>{_tg_esc(c.get('raw_delay', '1-10'))}</code> | ⏳ <b>Dwell:</b> <code>{_tg_esc(c.get('final_dwell', '5-12'))}</code>\n"
                    f"• ⚡ <b>Workers:</b> <code>{c.get('workers', 1)}</code> | 🌐 <b>Proxy:</b> <code>{_tg_esc(c.get('raw_proxy', 'none'))}</code> | 🧭 <b>Ref:</b> <code>{_tg_esc(c.get('raw_ref', 'auto'))}</code>"
                    f"{steps_detail}"
                )
            return "Profile not found."

        if scr == "profile_edit_hub":
            idx = _safe_int(kw.get("idx", 0), 0, min_v=0)
            draft = kw.get("draft") or {}
            orig_mode = kw.get("orig_mode", "Direct URL")
            pname = draft.get("prof_name") or f"Profile #{idx + 1}"
            if draft.get("funnel_urls") and len(draft.get("funnel_urls")) >= 2:
                cur_mode = f"Multi-Step Funnel ({len(draft['funnel_urls'])} Steps)"
            elif isinstance(draft.get("pacer"), dict):
                cur_mode = f"Smart Mode ({str(draft['pacer'].get('type', 'burst')).upper()})"
            else:
                cur_mode = "Direct URL"

            mode_badge = f"<code>{_tg_esc(cur_mode)}</code>" if cur_mode == orig_mode else f"<code>{_tg_esc(orig_mode)}</code> ➡️ <code>{_tg_esc(cur_mode)}</code>"

            steps_block = ""
            if draft.get("funnel_urls") and len(draft.get("funnel_urls")) >= 2:
                s_rows = []
                for s_i, st_v in enumerate(draft["funnel_urls"], 1):
                    clean_sv = str(st_v).replace("click:", "", 1) if str(st_v).lower().startswith("click:") else str(st_v)
                    kind_s = "URL" if s_i == 1 or clean_sv.startswith(("http://", "https://")) else ("Auto" if clean_sv.lower() == "auto" else "Click")
                    s_rows.append(f"  • <b>Step {s_i} ({kind_s}):</b> <code>{_tg_esc(clean_sv)}</code>")
                steps_block = (
                    "\n\n🔀 <b>Funnel Steps (Tap a Step button below to edit):</b>\n"
                    + "\n".join(s_rows)
                    + f"\n  • <b>Step Gap:</b> <code>{_tg_esc(draft.get('funnel_gap', '2-5'))}</code>"
                )
            else:
                cur_u = (draft.get("urls") or [""])[0]
                steps_block = f"\n• 🔗 <b>Target URL:</b> <code>{_tg_esc(cur_u)}</code>"

            return (
                f"✏️ <b>Smart Profile Editor — <code>{_tg_esc(pname)}</code></b>\n"
                f"• 🎯 <b>Mode:</b> {mode_badge}\n"
                f"• 🔢 <b>Hits:</b> <code>{draft.get('total', 10)}</code> | ⏱ <b>Delay:</b> <code>{_tg_esc(draft.get('raw_delay', '1-10'))}</code> | ⏳ <b>Dwell:</b> <code>{_tg_esc(draft.get('final_dwell', '5-12'))}</code>\n"
                f"• ⚡ <b>Workers:</b> <code>{draft.get('workers', 1)}</code> | 🌐 <b>Proxy:</b> <code>{_tg_esc(draft.get('raw_proxy', 'none'))}</code>\n"
                f"• 🧭 <b>Referer:</b> <code>{_tg_esc(draft.get('raw_ref', 'auto'))}</code>"
                f"{steps_block}\n\n"
                "👇 <b>Tap any field or step button below to edit it directly, then tap Save Changes:</b>"
            )

        if scr == "profile_edit_field":
            idx = _safe_int(kw.get("idx", 0), 0, min_v=0)
            field = str(kw.get("field") or "")
            draft = kw.get("draft") or {}
            pname = draft.get("prof_name") or f"Profile #{idx + 1}"
            if field == "step_item":
                s_idx = _safe_int(kw.get("step_idx", 0), 0, min_v=0)
                f_list = list(draft.get("funnel_urls") or [])
                raw_cur = f_list[s_idx] if 0 <= s_idx < len(f_list) else ""
                clean_cur = str(raw_cur).replace("click:", "", 1) if str(raw_cur).lower().startswith("click:") else str(raw_cur)
                hint_txt = "Send new <b>Landing URL</b> in chat:" if s_idx == 0 else "Send new <b>Button Text(s)</b> (e.g. <code>FREE, Call Now</code>) or URL in chat:"
                return (
                    f"✏️ <b>Editing Step {s_idx + 1} — <code>{_tg_esc(pname)}</code></b>\n\n"
                    f"📋 <b>Current Value (Tap to Copy):</b>\n<code>{_tg_esc(clean_cur)}</code>\n\n"
                    f"{hint_txt}"
                )

            field_titles = {
                "name": ("Profile Name", draft.get("prof_name", ""), "Send new <b>Profile Name</b> in chat:"),
                "mode": ("Campaign Mode", "Multi-Step Funnel" if draft.get("funnel_urls") else ("Smart Mode" if isinstance(draft.get("pacer"), dict) else "Direct URL"), "Tap the desired <b>Campaign Mode</b> below:"),
                "url": ("Target URL", (draft.get("urls") or [""])[0], "Send new <b>Target URL</b> in chat:"),
                "total": ("Total Hits / Sessions", str(draft.get("total", 10)), "Tap a preset or send custom <b>Total Hits</b> in chat:"),
                "raw_delay": ("Delay Between Hits", str(draft.get("raw_delay", "1-10")), "Tap a preset or send custom <b>Delay</b> (e.g. <code>2-8</code>) in chat:"),
                "final_dwell": ("Final Dwell Time", str(draft.get("final_dwell", "5-12")), "Tap a preset or send custom <b>Dwell Time</b> (e.g. <code>5-12</code>) in chat:"),
                "funnel_gap": ("Step-to-Step Gap", str(draft.get("funnel_gap", "2-5")), "Tap a preset or send custom <b>Step Gap</b> (e.g. <code>2-5</code>) in chat:"),
                "workers": ("Parallel Workers", str(draft.get("workers", 1)), "Select <b>Parallel Workers</b> below:"),
                "raw_proxy": ("Proxy Setup", str(draft.get("raw_proxy", "none")), "Tap a saved proxy file, <b>Direct (No Proxy)</b>, or paste new proxy lines in chat:"),
                "raw_ref": ("Referer URL", str(draft.get("raw_ref", "auto")), "Tap <b>Auto Social Referer</b> or send custom Referer URL in chat:"),
            }
            lbl, cur_v, prompt_line = field_titles.get(field, ("Field", "", "Send new value in chat:"))
            return (
                f"✏️ <b>Editing {lbl} — <code>{_tg_esc(pname)}</code></b>\n\n"
                f"📋 <b>Current Value (Tap to Copy):</b>\n<code>{_tg_esc(cur_v)}</code>\n\n"
                f"{prompt_line}"
            )

        if scr == "profile_del_confirm":
            profs = load_profiles()
            idx = kw.get("idx", 0)
            pname = profs[idx]["name"] if 0 <= idx < len(profs) else "Profile"
            return f"🗑️ Delete <b>{_tg_esc(pname)}</b>?\nThis cannot be undone."

        if scr == "pc_info":
            now_t = time.perf_counter()
            if not self._cached_pc_info or (now_t - self._cached_pc_ts) > 5.0 or kw.get("force_refresh"):
                self._cached_pc_info = collect_pc_system_info()
                self._cached_pc_ts = now_t
            pc = self._cached_pc_info
            deps = pc.get("deps") or {}
            return (
                "💻 <b>PC / System Information (Live)</b>\n"
                f"• 🖥️ <b>OS:</b> <code>{_tg_esc(pc['os'])}</code>\n"
                f"• 🐍 <b>Python:</b> <code>{_tg_esc(pc['python'])}</code>\n"
                f"• 🧠 <b>CPU:</b> <code>{_tg_esc(pc['cpu_name'])}</code>\n"
                f"• ⚡ <b>CPU Load:</b> <code>{_tg_esc(pc['cpu_usage'])}</code> ({_tg_esc(pc['cpu_cores'])} cores)\n"
                f"• 🧵 <b>RAM:</b> <code>{_tg_esc(pc['ram_used'])} / {_tg_esc(pc['ram_total'])}</code> ({_tg_esc(pc['ram_pct'])}) • Avail: <code>{_tg_esc(pc['ram_avail'])}</code>\n"
                f"• 💾 <b>Disk:</b> <code>{_tg_esc(pc['disk_used'])} / {_tg_esc(pc['disk_total'])}</code> ({_tg_esc(pc['disk_pct'])}) • Free: <code>{_tg_esc(pc['disk_free'])}</code>\n"
                f"• ⏱️ <b>System Uptime:</b> <code>{_tg_esc(pc['sys_uptime'])}</code>\n"
                f"• 🚀 <b>Process Runtime:</b> <code>{_tg_esc(pc['proc_runtime'])}</code> (PID: <code>{pc['pid']}</code>)\n"
                f"• 📁 <b>Working Dir:</b> <code>{_tg_esc(pc['cwd'])}</code>\n"
                f"• 🏷️ <b>App Version:</b> <code>{_tg_esc(pc['app_version'])}</code>\n"
                f"• 🌍 <b>Internet:</b> <code>{_tg_esc(pc['internet'])}</code>\n"
                f"• 📦 <b>Deps:</b> PW={_tg_esc(deps.get('playwright'))} | Stealth={_tg_esc(deps.get('stealth'))} | TLS={_tg_esc(deps.get('curl_cffi'))}"
            )

        if scr == "cfg_overview":
            lc = load_last_config() or {}
            tg_cfg = load_telegram_config() or {}
            masked_tok = _mask_token(tg_cfg.get("bot_token", "")) if tg_cfg.get("bot_token") else "Not Set"
            masked_chat = str(tg_cfg.get("chat_id", ""))
            if len(masked_chat) > 4:
                masked_chat = masked_chat[:2] + "***" + masked_chat[-2:]
            target_u = (lc.get("urls") or ["None"])[0]
            return (
                "⚙️ <b>Configuration Overview</b>\n"
                f"• 🌐 <b>Engine:</b> <code>{st['engine'].upper()}</code>\n"
                f"• 🛡️ <b>Security Tier:</b> <code>{st['security_level'].upper()}</code>\n"
                f"• 👁️ <b>PW Display:</b> <code>{'Headless' if st['pw_headless'] else 'Visible'}</code>\n"
                f"• ⚡ <b>Parallel Workers:</b> <code>{st['workers']}</code>\n"
                f"• 📱 <b>Traffic Sources:</b> <code>{_tg_esc(format_source_choice(st.get('traffic_source', 'auto')))}</code>\n"
                f"• 🌐 <b>Active Proxy:</b> <code>{_tg_esc(px_cur)}</code>\n"
                f"• 🎯 <b>Last Target:</b> <code>{_tg_esc(short_url(target_u, 38))}</code>\n"
                f"• 🔢 <b>Last Hits / Delay / Dwell:</b> <code>{lc.get('total', DEFAULT_CLICKS)}</code> | <code>{_tg_esc(lc.get('raw_delay', DEFAULT_DELAY))}</code> | <code>{_tg_esc(lc.get('final_dwell', DEFAULT_FINAL_DWELL))}</code>\n"
                f"• 🔐 <b>Telegram Auth:</b> Token <code>{_tg_esc(masked_tok)}</code> | Chat <code>{_tg_esc(masked_chat)}</code>"
            )

        if scr == "app_controls":
            is_act = bool(snap.get("active"))
            is_pau = self.is_paused()
            state_badge = "⏸️ PAUSED" if (is_act and is_pau) else ("🟢 RUNNING" if is_act else "⚪ IDLE / READY")
            res_pending = load_resume_state()
            res_line = f"{res_pending['done']}/{res_pending['total']} hits saved" if res_pending else "None"
            return (
                "🎛️ <b>Application Controls</b>\n"
                f"• 📡 <b>Process State:</b> <b>{state_badge}</b> (PID: <code>{os.getpid()}</code>)\n"
                f"• 📊 <b>Session Progress:</b> <code>{snap.get('done', 0)}/{snap.get('total', 0)}</code> (OK: {snap.get('ok', 0)} | Fail: {snap.get('fail', 0)})\n"
                f"• 💾 <b>Saved Resume State:</b> <code>{_tg_esc(res_line)}</code>\n\n"
                "Choose a validated control action below:"
            )

        if scr == "ctrl_confirm":
            act_c = kw.get("action", "")
            desc_map = {
                "rerun": "Re-run the last saved campaign configuration now?",
                "clear_resume": "Delete saved incomplete session state (resume_state.json)?",
            }
            return (
                "⚠️ <b>Confirm Control Action</b>\n\n"
                f"{_tg_esc(desc_map.get(act_c, 'Proceed with this action?'))}"
            )

        if scr == "logs_diag":
            all_lines = read_tail_lines(TRAFFIC_LOG_FILE, max_lines=60)
            if not all_lines:
                all_lines = read_tail_lines(AUDIT_LOG_FILE, max_lines=30)
            per_page = 10
            total_pages = max(1, (len(all_lines) + per_page - 1) // per_page)
            page_idx = min(max(0, _safe_int(kw.get("page", 0), 0)), total_pages - 1)
            rev_lines = list(reversed(all_lines))
            chunk = rev_lines[page_idx * per_page : (page_idx + 1) * per_page]
            formatted_logs = "\n".join(f"• <code>{_tg_esc(ln[:95])}</code>" for ln in chunk) if chunk else "<i>No log entries recorded yet.</i>"
            return (
                f"📜 <b>Logs & Diagnostics</b> (Page {page_idx + 1}/{total_pages})\n"
                f"• 📁 <b>Log File:</b> <code>logs/traffic.log</code>\n"
                f"• 🛡️ <b>Audit File:</b> <code>logs/tg_audit.log</code>\n\n"
                f"{formatted_logs}"
            )

        if scr == "net_status":
            net_ok, net_str = check_internet_connectivity(timeout=2.5)
            entries = parse_proxy_entries_with_meta(px_cur)
            prov_counts = {}
            for e in entries:
                pv = e.get("provider", "Custom")
                prov_counts[pv] = prov_counts.get(pv, 0) + 1
            prov_str = ", ".join(f"{k}:{v}" for k, v in list(prov_counts.items())[:4]) if prov_counts else "Direct (No Proxy)"
            return (
                "🌐 <b>Network & Proxy Status</b>\n"
                f"• 📶 <b>Internet:</b> {'🟢' if net_ok else '🔴'} <code>{_tg_esc(net_str)}</code>\n"
                f"• 🔌 <b>Active Proxy Spec:</b> <code>{_tg_esc(px_cur)}</code>\n"
                f"• 📦 <b>Loaded Pool Size:</b> <code>{len(entries)}</code> proxies\n"
                f"• 🏢 <b>Providers:</b> <code>{_tg_esc(prov_str)}</code>"
            )

        if scr == "last_summary":
            with self._lock:
                sdata = dict(self._last_summary_data) if isinstance(self._last_summary_data, dict) else None
            return self.format_summary_html(sdata, title="📋 <b>LAST SESSION SUMMARY REPORT</b>")

        if scr == "help_cmds":
            return (
                "❓ <b>Help & Telegram Commands</b>\n"
                "• <code>/menu</code> — Open Main Control Dashboard\n"
                "• <code>/status</code> — Live Runtime Monitor\n"
                "• <code>/summary</code> — Full Last Session Summary Report\n"
                "• <code>/pc</code> — Real-time PC / System Information\n"
                "• <code>/config</code> — Current Configuration Overview\n"
                "• <code>/network</code> — Network & Proxy Health Status\n"
                "• <code>/logs</code> — Recent Logs & Diagnostics\n"
                "• <code>/pause</code> / <code>/resume</code> / <code>/stop</code> — Session Controls\n\n"
                "<i>Tip: Tap the bottom Menu bar buttons anytime so chat stays clean without clutter.</i>"
            )

        if scr == "wizard" and wiz:
            return wiz.get("prompt_text", "Setup:")

        # Main Dashboard
        with self._lock:
            sdata = dict(self._last_summary_data) if isinstance(self._last_summary_data, dict) else None
        last_line = ""
        if sdata:
            s_ok = sdata.get("ok_count", 0)
            s_err = sdata.get("fail_count", 0)
            s_tot = sdata.get("total_done", s_ok + s_err)
            s_rate = sdata.get("rate", 0.0)
            s_dur = sdata.get("duration_str", "0.0s")
            s_avg = sdata.get("avg_ms", 0.0)
            s_ios = sdata.get("ios_count", 0)
            s_and = sdata.get("android_count", 0)
            cc_map = sdata.get("countries") or {}
            top_cc = ", ".join(f"{k}:{v}" for k, v in sorted(cc_map.items(), key=lambda x: -x[1])[:3])
            src_map = sdata.get("app_hits") or {}
            top_src = ", ".join(f"{k}:{v}" for k, v in sorted(src_map.items(), key=lambda x: -x[1])[:3])
            last_line = (
                f"\n\n📊 <b>Last Run Summary ({_tg_esc(sdata.get('mode', 'RUN'))}):</b>\n"
                f"• ✅ <b>OK:</b> <code>{s_ok}/{s_tot}</code> ({s_rate}%) | ❌ <b>ERR:</b> <code>{s_err}</code>\n"
                f"• ⏱ <b>Time:</b> <code>{_tg_esc(s_dur)}</code> | ⚡ <b>Avg:</b> <code>{s_avg}ms</code> | 📱 <code>iOS:{s_ios} And:{s_and}</code>"
            )
            if top_src:
                last_line += f"\n• 📲 <b>Sources:</b> <code>{_tg_esc(top_src)}</code>"
            if top_cc:
                last_line += f"\n• 🌍 <b>Countries:</b> <code>{_tg_esc(top_cc)}</code>"
        elif snap.get("status_text") and snap["status_text"] not in ("Ready", "At Main Menu"):
            last_line = f"\n📊 <b>Last Run:</b> <code>{_tg_esc(snap['status_text'])}</code>"
        state_line = "🟢 <b>ACTIVE</b>" if snap.get("active") else "⚪ <b>IDLE / READY</b>"
        return (
            f"📡 <b>STATUS:</b> {state_line} ({env_name})\n"
            f"⚙️ <code>{_tg_esc(eng_str)}</code> • 🌐 <code>{_tg_esc(px_cur)}</code>"
            f"{last_line}"
        )

    def _inject_nav_row(self, kb, has_prev=False, has_next=False, show_menu=True):
        rows = list((kb or {}).get("inline_keyboard") or [])
        nav_btns = []
        if has_prev:
            nav_btns.append({"text": "⬅️ Prev", "callback_data": "wiz:back"})
        if has_next:
            nav_btns.append({"text": "Next ➡️", "callback_data": "wiz:next"})
        if show_menu:
            nav_btns.append({"text": "🏠 Menu", "callback_data": "nav:main"})
        # Avoid duplicating identical nav rows if already present
        existing_cb = {b.get("callback_data") for r in rows for b in r}
        filtered = [b for b in nav_btns if b.get("callback_data") not in existing_cb]
        if filtered:
            rows.append(filtered)
        return {"inline_keyboard": rows}

    def _build_screen_kb(self):
        with self._lock:
            scr = self._screen
            kw = dict(self._screen_kw)
            wiz = dict(self._wizard) if self._wizard else None
        if scr == "wizard" and wiz:
            has_prev = bool(wiz.get("history"))
            has_next = bool(wiz.get("forward_history")) or bool(wiz.get("default_next_val"))
            return self._inject_nav_row(
                wiz.get("markup", {"inline_keyboard": []}),
                has_prev=has_prev,
                has_next=has_next,
                show_menu=True,
            )
        eff_kw = dict(kw)
        if scr == "running":
            eff_kw["paused"] = self.is_paused()
        elif scr == "app_controls":
            with self._lock:
                eff_kw["active"] = bool(self._runtime_snapshot.get("active"))
            eff_kw["paused"] = self.is_paused()
        elif scr == "logs_diag":
            all_lines = read_tail_lines(TRAFFIC_LOG_FILE, max_lines=60) or read_tail_lines(AUDIT_LOG_FILE, max_lines=30)
            eff_kw["total_pages"] = max(1, (len(all_lines) + 9) // 10)
        if scr == "main":
            with self._lock:
                eff_kw["active"] = bool(self._runtime_snapshot.get("active"))
                eff_kw["has_summary"] = bool(self._last_summary_data)
        elif scr == "last_summary":
            with self._lock:
                sdata = dict(self._last_summary_data) if isinstance(self._last_summary_data, dict) else {}
            csv_p = sdata.get("csv_path") or ""
            eff_kw["has_csv"] = bool(csv_p and os.path.isfile(csv_p))
        kb = build_screen_markup(scr, **eff_kw)
        if scr not in ("main", "resume", "running"):
            rows = list((kb or {}).get("inline_keyboard") or [])
            existing_cbs = {b.get("callback_data") for r in rows for b in r}
            has_any_back = any(
                b.get("callback_data") in ("nav:back", "wiz:back") or "Back" in str(b.get("text", ""))
                for r in rows for b in r
            )
            if not has_any_back:
                nav_row = []
                if "nav:back" not in existing_cbs:
                    nav_row.append({"text": "⬅️ Back", "callback_data": "nav:back"})
                if "nav:main" not in existing_cbs:
                    nav_row.append({"text": "🏠 Menu", "callback_data": "nav:main"})
                if nav_row:
                    rows.append(nav_row)
            kb = {"inline_keyboard": rows}
        return kb

    def render_screen(self, force_new=False):
        if not self.enabled:
            return
        if not getattr(self, "_menu_btn_synced", False):
            self._menu_btn_synced = True
            threading.Thread(
                target=configure_telegram_menu_button,
                args=(self.tg["bot_token"], self.tg["chat_id"]),
                daemon=True,
            ).start()
        with self._render_lock:
            text = self._build_screen_text()
            kb = self._build_screen_kb()
            sig = f"{text}|{json.dumps(kb, sort_keys=True)}"
            if not force_new and self._panel_msg_id and sig == self._last_render_sig:
                return
            try:
                if self._panel_msg_id and not force_new:
                    if edit_telegram_message(self.tg["bot_token"], self.tg["chat_id"], self._panel_msg_id, text, reply_markup=kb):
                        self._last_render_sig = sig
                        return
                old_mid = self._panel_msg_id
                mid = send_telegram_message(self.tg["bot_token"], self.tg["chat_id"], text, reply_markup=kb)
                if isinstance(mid, int):
                    self._panel_msg_id = mid
                    self._last_render_sig = sig
                    _save_panel_msg_id(mid)
                    if old_mid and old_mid != mid:
                        delete_telegram_message_safe(self.tg["bot_token"], self.tg["chat_id"], old_mid)
            except Exception:
                pass

    def ensure_control_panel(self, force_refresh=False):
        with self._lock:
            if self._runtime_snapshot.get("active"):
                if self._screen not in (
                    "stop_confirm", "settings", "set_social", "pw_setup",
                    "proxy_mgr", "proxy_region", "err_recovery",
                    "pc_info", "cfg_overview", "app_controls", "ctrl_confirm",
                    "logs_diag", "net_status", "help_cmds"
                ):
                    self._screen = "running"
            else:
                if self._screen in ("running", "stop_confirm", "err_recovery"):
                    self._screen = "main"
        self.render_screen(force_new=force_refresh)

    def _sync_bottom_bar_once(self):
        if not self.enabled or not self.tg:
            return
        configure_telegram_menu_button(self.tg["bot_token"], self.tg["chat_id"])
        try:
            mid = send_telegram_message(
                self.tg["bot_token"],
                self.tg["chat_id"],
                "✨",
                reply_markup=build_remove_reply_keyboard(),
            )
            if isinstance(mid, int):
                def _del_bar(m_id):
                    time.sleep(0.8)
                    delete_telegram_message_safe(self.tg["bot_token"], self.tg["chat_id"], m_id)
                threading.Thread(target=_del_bar, args=(mid,), daemon=True).start()
        except Exception:
            pass

    def track_bot_message_id(self, mid):
        if not isinstance(mid, int) or mid <= 0:
            return
        with self._lock:
            if mid not in self._tracked_msg_ids:
                self._tracked_msg_ids.append(mid)
                if len(self._tracked_msg_ids) > 80:
                    self._tracked_msg_ids = self._tracked_msg_ids[-80:]
            cur_panel = self._panel_msg_id
            tracked_copy = list(self._tracked_msg_ids)
        _save_panel_msg_id(cur_panel, tracked_copy)

    def cleanup_chat_messages(self, clear_commands=False):
        """Deletes all tracked bot messages (control panel, menus, summaries) so chat stays completely clean when script stops."""
        tg_cfg = self.tg or load_telegram_config()
        if not tg_cfg:
            return
        token = str(tg_cfg.get("bot_token", "")).strip()
        chat_id = str(tg_cfg.get("chat_id", "")).strip()
        if not token or not chat_id:
            return

        with self._lock:
            _, disk_tracked = _load_saved_tg_panel_state()
            all_ids = []
            for m in ([self._panel_msg_id] + list(self._tracked_msg_ids) + disk_tracked):
                if isinstance(m, int) and m > 0 and m not in all_ids:
                    all_ids.append(m)
            self._panel_msg_id = None
            self._tracked_msg_ids.clear()
            self._last_render_sig = ""

        for m_id in reversed(all_ids):
            try:
                delete_telegram_message_safe(token, chat_id, m_id)
            except Exception:
                pass

        _save_panel_msg_id(None, [])
        if clear_commands:
            try:
                _tg_api_call(token, "deleteMyCommands", {})
            except Exception:
                pass

    def start_background(self):
        self.tg = load_telegram_config()
        self.enabled = bool(self.tg)
        if not self.enabled or (self._thread and self._thread.is_alive()):
            return
        # Clean up any leftover menu/messages from an abrupt shutdown (e.g. PC power off) before showing fresh menu
        self.cleanup_chat_messages(clear_commands=False)
        self._cleaned_on_exit = False
        self._stop_ev.clear()
        self._thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._thread.start()
        threading.Thread(target=self._sync_bottom_bar_once, daemon=True).start()

    def stop_background(self, clean_chat=True):
        self._stop_ev.set()
        if clean_chat:
            with self._lock:
                if self._cleaned_on_exit:
                    return
                self._cleaned_on_exit = True
            self.cleanup_chat_messages(clear_commands=True)

    def _send_ephemeral(self, text, ttl_sec=3.0):
        if not self.enabled:
            return
        try:
            msg_id = send_telegram_message(self.tg["bot_token"], self.tg["chat_id"], text)
            if isinstance(msg_id, int) and ttl_sec > 0:
                def _cleanup(mid):
                    time.sleep(ttl_sec)
                    delete_telegram_message_safe(self.tg["bot_token"], self.tg["chat_id"], mid)
                threading.Thread(target=_cleanup, args=(msg_id,), daemon=True).start()
        except Exception:
            pass

    def _render_wizard_step_state(self, wiz, step_name, prompt_text, markup, default_next_val=None):
        prev_step = wiz.get("step")
        prev_prompt = wiz.get("prompt_text")
        prev_markup = wiz.get("markup")
        prev_def_next = wiz.get("default_next_val")
        if prev_step and prev_prompt and prev_markup and prev_step != step_name:
            hist = wiz.setdefault("history", [])
            if not hist or hist[-1].get("step") != prev_step:
                hist.append({
                    "step": prev_step,
                    "prompt_text": prev_prompt,
                    "markup": prev_markup,
                    "default_next_val": prev_def_next,
                })
        wiz["step"] = step_name
        wiz["prompt_text"] = prompt_text
        wiz["markup"] = markup
        wiz["default_next_val"] = default_next_val

    def _prompt_funnel_step_input(self, wiz, step_num, total_steps, pf):
        ex_f = pf.get("funnel_urls") if isinstance(pf.get("funnel_urls"), list) else []
        existing_val = ""
        if 0 <= (step_num - 1) < len(ex_f):
            raw_sv = str(ex_f[step_num - 1] or "")
            existing_val = raw_sv.replace("click:", "", 1) if raw_sv.lower().startswith("click:") else raw_sv

        kb_rows = []
        if step_num == 1:
            prompt_lbl = "Landing Page URL (Step 1)"
            hint_extra = f"\nCurrent: <code>{_tg_esc(existing_val)}</code>" if existing_val else ""
            def_next = existing_val or None
        else:
            prompt_lbl = f"Button Text(s) (comma-separated) or URL (Step {step_num}/{total_steps})"
            hint_extra = f"\nSaved: <code>{_tg_esc(existing_val)}</code>" if existing_val else "\n<i>Example:</i> <code>FREE, Call Now, Tap to Install</code>"
            kb_rows.append([{"text": "🤖 Auto Link", "callback_data": "wiz:val:auto"}])
            def_next = existing_val or "auto"

        if existing_val:
            kb_rows.append([{"text": f"Keep: {short_url(existing_val, 24)}", "callback_data": f"wiz:val:{existing_val}"}])

        self._render_wizard_step_state(
            wiz,
            "funnel_item",
            (
                f"🔀 <b>Multi-Step Funnel ({total_steps} Steps)</b>\n"
                f"📍 <b>Step {step_num} of {total_steps}</b>{hint_extra}\n\n"
                f"Send <b>{prompt_lbl}</b> or tap <b>Next ➡️</b>:"
            ),
            {"inline_keyboard": kb_rows},
            default_next_val=def_next,
        )

    def _build_mode_entry_step(self, wiz, mode_type, prefill):
        title_map = {
            "direct": "🎯 Direct URL Setup",
            "funnel": "🔀 Multi-Step Funnel Setup",
            "smartlink": "🔗 Smart Link Setup",
            "burst": "🌊 Smart Burst Setup",
            "schedule": "🕒 Timezone Schedule Setup",
        }
        if mode_type == "funnel":
            ex_f = prefill.get("funnel_urls") if isinstance(prefill.get("funnel_urls"), list) else []
            def_cnt = len(ex_f) if len(ex_f) >= 2 else 3
            self._render_wizard_step_state(
                wiz,
                "funnel_count",
                (
                    "🔀 <b>Multi-Step Funnel Setup</b>\n\n"
                    f"How many steps in this funnel? (2–10, default <b>{def_cnt}</b>)\n"
                    "Tap a step preset, tap <b>Next ➡️</b>, or send any step count in chat:"
                ),
                {
                    "inline_keyboard": [
                        [
                            {"text": "2 Steps", "callback_data": "wiz:val:2"},
                            {"text": "3 Steps", "callback_data": "wiz:val:3"},
                            {"text": "4 Steps", "callback_data": "wiz:val:4"},
                            {"text": "5 Steps", "callback_data": "wiz:val:5"},
                        ],
                    ]
                },
                default_next_val=str(def_cnt),
            )
        else:
            lbl = "Smart Link URL" if mode_type == "smartlink" else "Target URL(s)"
            existing_u = (prefill.get("urls") or [""])[0]
            hint_line = f"\nCurrent: <code>{_tg_esc(existing_u)}</code>" if existing_u else ""
            kb_rows = []
            if existing_u:
                kb_rows.append([{"text": f"Keep: {short_url(existing_u, 26)}", "callback_data": f"wiz:val:{existing_u}"}])
            self._render_wizard_step_state(
                wiz,
                "url",
                f"<b>{title_map.get(mode_type, 'Campaign Setup')}</b>{hint_line}\n\nSend <b>{lbl}</b> in chat:",
                {"inline_keyboard": kb_rows},
                default_next_val=existing_u or None,
            )

    def _start_wizard(self, mode_type, save_as_profile=False, edit_idx=None):
        prefill = {}
        prof_name = ""
        if edit_idx is not None:
            profs = load_profiles()
            if 0 <= edit_idx < len(profs):
                prof_name = profs[edit_idx]["name"]
                prefill = dict(profs[edit_idx]["cfg"])
                if prefill.get("smart_link_mode"):
                    mode_type = "smartlink"
                elif prefill.get("funnel_urls"):
                    mode_type = "funnel"
                elif isinstance(prefill.get("pacer"), dict):
                    mode_type = prefill["pacer"].get("type", "burst")
                else:
                    mode_type = "direct"

        with self._lock:
            self._screen = "wizard"
            self._last_render_sig = ""
            wiz_obj = {
                "step": "prof_name" if save_as_profile else ("funnel_count" if mode_type == "funnel" else "url"),
                "history": [],
                "forward_history": [],
                "default_next_val": None,
                "data": {
                    "type": mode_type,
                    "save_as_profile": save_as_profile,
                    "edit_idx": edit_idx,
                    "prof_name": prof_name,
                    "prefill": prefill,
                },
                "prompt_text": "",
                "markup": {"inline_keyboard": []},
            }
            if save_as_profile:
                default_pname = prof_name or f"Profile-{random.randint(100, 999)}"
                cur_hint = f"\nCurrent Name: <code>{_tg_esc(prof_name)}</code>" if prof_name else ""
                kb_rows = [[{"text": f"✨ Use: {default_pname}", "callback_data": f"wiz:val:{default_pname}"}]]
                wiz_obj["default_next_val"] = default_pname
                wiz_obj["prompt_text"] = (
                    f"📂 <b>{'Edit Saved Profile' if edit_idx is not None else 'Create New Profile'}</b>{cur_hint}\n\n"
                    f"Send <b>Profile Name</b> in chat (or tap button / Next ➡️ for <code>{_tg_esc(default_pname)}</code>):"
                )
                wiz_obj["markup"] = {"inline_keyboard": kb_rows}
            else:
                self._build_mode_entry_step(wiz_obj, mode_type, prefill)
            self._wizard = wiz_obj
        self._log_remote_event(f"Opened {mode_type.upper()} wizard (profile={save_as_profile})")
        self.render_screen(force_new=False)

    def _wizard_go_back(self):
        with self._lock:
            wiz = self._wizard
            self._last_render_sig = ""
            if wiz and wiz.get("history"):
                fwd = wiz.setdefault("forward_history", [])
                fwd.append({
                    "step": wiz["step"],
                    "prompt_text": wiz["prompt_text"],
                    "markup": wiz["markup"],
                    "default_next_val": wiz.get("default_next_val"),
                })
                prev = wiz["history"].pop()
                wiz["step"] = prev["step"]
                wiz["prompt_text"] = prev["prompt_text"]
                wiz["markup"] = prev["markup"]
                wiz["default_next_val"] = prev.get("default_next_val")
                self._screen = "wizard"
                step_back_name = prev["step"]
            else:
                w_data = (wiz or {}).get("data") or {}
                w_type = w_data.get("type")
                self._wizard = None
                if w_type in ("burst", "schedule"):
                    self._screen = "smart_sub"
                elif w_data.get("save_as_profile") or w_data.get("edit_idx") is not None:
                    self._screen = "profiles"
                else:
                    self._screen = "main"
                step_back_name = self._screen
        self._log_remote_event(f"Wizard Prev <- {step_back_name}")
        self.render_screen(force_new=False)

    def _wizard_go_next(self):
        with self._lock:
            wiz = self._wizard
            self._last_render_sig = ""
            if not wiz:
                return
            fwd = wiz.get("forward_history") or []
            had_fwd = bool(fwd)
            if had_fwd:
                hist = wiz.setdefault("history", [])
                hist.append({
                    "step": wiz["step"],
                    "prompt_text": wiz["prompt_text"],
                    "markup": wiz["markup"],
                    "default_next_val": wiz.get("default_next_val"),
                })
                nxt = fwd.pop()
                wiz["step"] = nxt["step"]
                wiz["prompt_text"] = nxt["prompt_text"]
                wiz["markup"] = nxt["markup"]
                wiz["default_next_val"] = nxt.get("default_next_val")
                self._screen = "wizard"
                step_nxt_name = nxt["step"]
                def_val = None
            else:
                def_val = wiz.get("default_next_val")
                if not def_val:
                    self._ack_cb_async("", "Send value in chat or tap a preset")
                    return
                step_nxt_name = f"default:{def_val}"
        self._log_remote_event(f"Wizard Next -> {step_nxt_name}")
        if not had_fwd and def_val:
            self._advance_wizard_text(str(def_val))
            return
        self.render_screen(force_new=False)

    def _handle_uploaded_proxy_doc(self, doc):
        fname = doc.get("file_name") or "tg_proxies.txt"
        fid = doc.get("file_id")
        if not str(fname).lower().endswith(".txt"):
            self._send_ephemeral("⚠️ Please upload a .txt proxy file.", ttl_sec=3.5)
            return
        saved_name = download_telegram_txt_document(self.tg["bot_token"], fid, fname)
        if not saved_name:
            self._send_ephemeral("❌ Could not download proxy file.", ttl_sec=3.5)
            return
        with self._lock:
            self._active_proxy_spec = saved_name
            in_wiz_proxy = (self._screen == "wizard" and self._wizard and self._wizard.get("step") == "proxy")
        lc = load_last_config()
        if lc:
            lc["raw_proxy"] = saved_name
            save_last_config(lc)
        if in_wiz_proxy:
            self._advance_wizard_text(saved_name)
        else:
            self._send_ephemeral(f"✅ Uploaded & selected: <code>{_tg_esc(saved_name)}</code>", ttl_sec=3.5)
            self.render_screen(force_new=True)

    def _advance_wizard_text(self, text):
        with self._lock:
            wiz = self._wizard
            if wiz:
                wiz["forward_history"] = []
            self._last_render_sig = ""
        if not wiz:
            return False
        step = wiz["step"]
        data = wiz["data"]
        pf = data.get("prefill") or {}
        self._log_remote_event(f"Wizard [{data.get('type', '').upper()} • {step}] <- {text.strip()[:48]}")

        if step == "prof_name":
            chosen_name = text.strip() or data.get("prof_name") or f"Profile-{random.randint(100, 999)}"
            data["prof_name"] = chosen_name
            cur_type = data.get("type", "direct")
            type_labels = {
                "direct": "🎯 Direct URL",
                "funnel": "🔀 Multi-Step Funnel",
                "burst": "🌊 Smart Burst",
                "schedule": "🕒 Timezone Schedule",
            }
            cur_lbl = type_labels.get(cur_type, "🎯 Direct URL")
            with self._lock:
                self._render_wizard_step_state(
                    wiz,
                    "prof_mode",
                    (
                        f"📂 <b>Profile:</b> <code>{_tg_esc(chosen_name)}</code>\n"
                        f"Current Mode: <b>{cur_lbl}</b>\n\n"
                        "Choose <b>Campaign Type</b> for this profile:"
                    ),
                    {
                        "inline_keyboard": [
                            [
                                {"text": "🎯 Direct URL", "callback_data": "wiz:val:direct"},
                                {"text": "🔀 Multi-Step Funnel", "callback_data": "wiz:val:funnel"},
                            ],
                            [
                                {"text": "🌊 Smart Burst", "callback_data": "wiz:val:burst"},
                                {"text": "🕒 Timezone Schedule", "callback_data": "wiz:val:schedule"},
                            ],
                        ]
                    },
                    default_next_val=cur_type,
                )
            self.render_screen(force_new=False)
            return True

        if step == "prof_mode":
            raw_m = text.strip().lower()
            if "funnel" in raw_m or raw_m == "2":
                m_sel = "funnel"
            elif "burst" in raw_m or raw_m == "3":
                m_sel = "burst"
            elif "sched" in raw_m or "tz" in raw_m or raw_m == "4":
                m_sel = "schedule"
            else:
                m_sel = "direct"
            data["type"] = m_sel
            with self._lock:
                self._build_mode_entry_step(wiz, m_sel, pf)
            self.render_screen(force_new=False)
            return True

        if step == "funnel_count":
            cnt = _safe_int(text, 3, min_v=2, max_v=10)
            data["funnel_total_steps"] = cnt
            data["funnel_collected"] = []
            data["funnel_cur_idx"] = 1
            with self._lock:
                self._prompt_funnel_step_input(wiz, 1, cnt, pf)
            self.render_screen(force_new=False)
            return True

        if step == "funnel_item":
            raw_val = text.strip()
            if not raw_val:
                return True
            total_s = _safe_int(data.get("funnel_total_steps", 3), 3, min_v=2, max_v=10)
            cur_s = _safe_int(data.get("funnel_cur_idx", 1), 1, min_v=1, max_v=total_s)
            collected = list(data.get("funnel_collected") or [])
            if cur_s == 1:
                entry = raw_val if raw_val.startswith(("http://", "https://")) else "https://" + raw_val
                data["url"] = entry
            else:
                entry = _classify_step_input(raw_val) or "auto"
            if len(collected) >= cur_s:
                collected[cur_s - 1] = entry
            else:
                collected.append(entry)
            data["funnel_collected"] = collected

            if cur_s < total_s:
                nxt_s = cur_s + 1
                data["funnel_cur_idx"] = nxt_s
                with self._lock:
                    self._prompt_funnel_step_input(wiz, nxt_s, total_s, pf)
            else:
                data["funnel_steps"] = list(collected)
                with self._lock:
                    self._render_wizard_step_state(
                        wiz,
                        "funnel_gap",
                        (
                            f"🔀 <b>All {total_s} Funnel Steps Ready</b>\n"
                            f"<code>{_tg_esc(' -> '.join(str(x).replace('click:', '', 1) for x in data['funnel_steps']))}</code>\n\n"
                            "Choose <b>Step-to-Step Gap</b> (or send e.g. <code>2-5</code>):"
                        ),
                        {
                            "inline_keyboard": [
                                [
                                    {"text": "1-3s (Fast)", "callback_data": "wiz:val:1-3"},
                                    {"text": "2-5s (Default)", "callback_data": "wiz:val:2-5"},
                                    {"text": "4-8s (Slow)", "callback_data": "wiz:val:4-8"},
                                ],
                                [{"text": "⬅️ Back", "callback_data": "wiz:back"}],
                            ]
                        },
                    )
            self.render_screen(force_new=False)
            return True

        if step == "url":
            raw_u = text.strip()
            if not raw_u:
                return True
            u = raw_u if raw_u.startswith(("http://", "https://")) else "https://" + raw_u
            data["url"] = u
            if data.get("type") == "direct":
                data["funnel_steps"] = None
            if False:
                pass
            elif data.get("type") == "schedule":
                with self._lock:
                    self._render_wizard_step_state(
                        wiz,
                        "tz_config",
                        (
                            f"🕒 <b>Timezone Schedule</b>\n"
                            f"✅ URL: <code>{_tg_esc(u)}</code>\n\n"
                            "Tap a Country/Duration preset or send <code>CC | Duration</code> (e.g. <code>US | 24h</code>):"
                        ),
                        {
                            "inline_keyboard": [
                                [
                                    {"text": "🇺🇸 US • 24h", "callback_data": "wiz:val:US|24h"},
                                    {"text": "🇺🇸 US • 12h", "callback_data": "wiz:val:US|12h"},
                                ],
                                [
                                    {"text": "🇬🇧 UK • 24h", "callback_data": "wiz:val:GB|24h"},
                                    {"text": "🇩🇪 DE • 24h", "callback_data": "wiz:val:DE|24h"},
                                ],
                                [{"text": "⬅️ Back", "callback_data": "wiz:back"}],
                            ]
                        },
                    )
            else:
                with self._lock:
                    self._render_wizard_step_state(
                        wiz,
                        "total",
                        (
                            f"🎯 <b>{data['type'].upper()} Setup</b>\n"
                            f"✅ URL: <code>{_tg_esc(u)}</code>\n\n"
                            "Choose or send <b>Total Hits</b>:"
                        ),
                        {
                            "inline_keyboard": [
                                [
                                    {"text": "10", "callback_data": "wiz:val:10"},
                                    {"text": "25", "callback_data": "wiz:val:25"},
                                    {"text": "50", "callback_data": "wiz:val:50"},
                                    {"text": "100", "callback_data": "wiz:val:100"},
                                ],
                                [{"text": "⬅️ Back", "callback_data": "wiz:back"}],
                            ]
                        },
                    )
            self.render_screen(force_new=False)
            return True

        if step == "tz_config":
            parts = [x.strip() for x in text.split("|")]
            data["tz_cc"] = (parts[0] if parts and parts[0] else "US").upper()
            data["tz_dur"] = parts[1] if len(parts) >= 2 and parts[1] else "24h"
            with self._lock:
                self._render_wizard_step_state(
                    wiz,
                    "total",
                    (
                        f"🕒 <b>Timezone Schedule</b> ({data['tz_cc']} • {data['tz_dur']})\n\n"
                        "Choose or send <b>Total Hits</b>:"
                    ),
                    {
                        "inline_keyboard": [
                            [
                                {"text": "20", "callback_data": "wiz:val:20"},
                                {"text": "50", "callback_data": "wiz:val:50"},
                                {"text": "100", "callback_data": "wiz:val:100"},
                                {"text": "200", "callback_data": "wiz:val:200"},
                            ],
                            [{"text": "⬅️ Back", "callback_data": "wiz:back"}],
                        ]
                    },
                )
            self.render_screen(force_new=False)
            return True

        if step == "funnel_steps":
            raw_steps = [x.strip() for x in text.split("|") if x.strip()]
            if not raw_steps:
                raw_steps = ["auto"]
            data["funnel_steps"] = [data["url"]] + [_classify_step_input(s) for s in raw_steps]
            with self._lock:
                self._render_wizard_step_state(
                    wiz,
                    "funnel_gap",
                    (
                        f"🔀 <b>Funnel Steps ({len(data['funnel_steps'])})</b>\n"
                        f"<code>{_tg_esc(' -> '.join(raw_steps))}</code>\n\n"
                        "Choose <b>Step-to-Step Gap</b> (or send e.g. <code>2-5</code>):"
                    ),
                    {
                        "inline_keyboard": [
                            [
                                {"text": "1-3s (Fast)", "callback_data": "wiz:val:1-3"},
                                {"text": "2-5s (Default)", "callback_data": "wiz:val:2-5"},
                                {"text": "4-8s (Slow)", "callback_data": "wiz:val:4-8"},
                            ],
                            [{"text": "⬅️ Back", "callback_data": "wiz:back"}],
                        ]
                    },
                )
            self.render_screen(force_new=False)
            return True

        if step == "funnel_gap":
            data["funnel_gap"] = text.strip() or "2-5"
            with self._lock:
                self._render_wizard_step_state(
                    wiz,
                    "total",
                    (
                        f"🔀 <b>Funnel Sessions</b> (Step Gap: {data['funnel_gap']})\n\n"
                        "Choose or send <b>Total Sessions</b>:"
                    ),
                    {
                        "inline_keyboard": [
                            [
                                {"text": "10", "callback_data": "wiz:val:10"},
                                {"text": "25", "callback_data": "wiz:val:25"},
                                {"text": "50", "callback_data": "wiz:val:50"},
                                {"text": "100", "callback_data": "wiz:val:100"},
                            ],
                            [{"text": "⬅️ Back", "callback_data": "wiz:back"}],
                        ]
                    },
                )
            self.render_screen(force_new=False)
            return True

        if step == "total":
            tot = _safe_int(text, 10, min_v=1, max_v=10000)
            data["total"] = tot
            if data.get("type") in ("burst", "schedule"):
                data["raw_delay"] = data["type"]
                with self._lock:
                    self._render_wizard_step_state(
                        wiz,
                        "dwell",
                        f"⏳ <b>Final Page Dwell Time</b> (Total: {tot})\n\nChoose dwell range or send e.g. <code>5-12</code>:",
                        {
                            "inline_keyboard": [
                                [
                                    {"text": "3-6s", "callback_data": "wiz:val:3-6"},
                                    {"text": "5-12s (Default)", "callback_data": "wiz:val:5-12"},
                                    {"text": "10-20s", "callback_data": "wiz:val:10-20"},
                                ],
                                [{"text": "⬅️ Back", "callback_data": "wiz:back"}],
                            ]
                        },
                    )
            else:
                with self._lock:
                    self._render_wizard_step_state(
                        wiz,
                        "delay",
                        f"⏱ <b>Delay Between Hits</b> (Total: {tot})\n\nChoose preset or send custom (e.g. <code>2-8</code> or <code>15</code>):",
                        {
                            "inline_keyboard": [
                                [
                                    {"text": "1-5s", "callback_data": "wiz:val:1-5"},
                                    {"text": "1-10s (Default)", "callback_data": "wiz:val:1-10"},
                                    {"text": "3-12s", "callback_data": "wiz:val:3-12"},
                                    {"text": "0s", "callback_data": "wiz:val:0"},
                                ],
                                [{"text": "⬅️ Back", "callback_data": "wiz:back"}],
                            ]
                        },
                    )
            self.render_screen(force_new=False)
            return True

        if step == "delay":
            data["raw_delay"] = text.strip() or DEFAULT_DELAY
            with self._lock:
                self._render_wizard_step_state(
                    wiz,
                    "dwell",
                    f"⏳ <b>Final Link Dwell Time</b> (Delay: {data['raw_delay']})\n\nChoose dwell time or send e.g. <code>5-12</code>:",
                    {
                        "inline_keyboard": [
                            [
                                {"text": "3-6s", "callback_data": "wiz:val:3-6"},
                                {"text": "5-12s (Default)", "callback_data": "wiz:val:5-12"},
                                {"text": "10-20s", "callback_data": "wiz:val:10-20"},
                                {"text": "0s", "callback_data": "wiz:val:0"},
                            ],
                            [{"text": "⬅️ Back", "callback_data": "wiz:back"}],
                        ]
                    },
                )
            self.render_screen(force_new=False)
            return True

        if step == "dwell":
            data["final_dwell"] = text.strip() or DEFAULT_FINAL_DWELL
            with self._lock:
                self._render_wizard_step_state(
                    wiz,
                    "workers",
                    f"⚡ <b>Parallel Workers</b> (Dwell: {data['final_dwell']})\n\nSelect worker count (1 or 2 max):",
                    {
                        "inline_keyboard": [
                            [
                                {"text": "1️⃣ 1 Worker (Safe)", "callback_data": "wiz:val:1"},
                                {"text": "2️⃣ 2 Parallel Workers", "callback_data": "wiz:val:2"},
                            ],
                            [{"text": "⬅️ Back", "callback_data": "wiz:back"}],
                        ]
                    },
                )
            self.render_screen(force_new=False)
            return True

        if step == "workers":
            w_val = 2 if _safe_int(text, 1, min_v=1, max_v=2) >= 2 else 1
            data["workers"] = w_val
            px_prompt, px_kb, px_def = _build_wizard_proxy_step_ui(wiz, data, self._active_proxy_spec)
            with self._lock:
                self._render_wizard_step_state(
                    wiz,
                    "proxy",
                    px_prompt,
                    px_kb,
                    default_next_val=px_def,
                )
            self.render_screen(force_new=False)
            return True

        if step == "proxy":
            raw_px_in = text.strip() or "none"
            clean_check_path = raw_px_in.split("@", 1)[0].strip() if "@" in raw_px_in else raw_px_in
            is_existing_file = (
                clean_check_path.lower() != "none"
                and (os.path.isfile(clean_check_path) or os.path.isfile(os.path.join(BASE_DIR, clean_check_path)))
            )
            if raw_px_in.lower() != "none" and not is_existing_file:
                is_profile_flow = bool(data.get("save_as_profile")) or (data.get("edit_idx") is not None)
                if not is_profile_flow:
                    tmp_rel, tmp_cnt = _save_temp_pasted_proxies(raw_px_in)
                    if tmp_rel and tmp_cnt > 0:
                        data["pending_pasted_proxies"] = raw_px_in
                        data["temp_proxy_rel"] = tmp_rel
                        with self._lock:
                            self._render_wizard_step_state(
                                wiz,
                                "proxy_save_choice",
                                (
                                    "🌐 <b>Proxy Storage Option</b>\n"
                                    f"• 📦 <b>Detected Proxies:</b> <b>{tmp_cnt}</b>\n\n"
                                    "Do you want to save these proxies permanently into your <code>proxies/</code> folder, "
                                    "or use them temporarily for this run only?"
                                ),
                                {
                                    "inline_keyboard": [
                                        [{"text": "💾 Save Permanently & Name File", "callback_data": "wiz:val:__SAVE_PERM__"}],
                                        [{"text": "⚡ Use Temporarily (This Run Only)", "callback_data": "wiz:val:__USE_TEMP__"}],
                                    ]
                                },
                                default_next_val="__USE_TEMP__",
                            )
                        self.render_screen(force_new=False)
                        return True
                saved_rel, added_n, tot_n, cc_sum = extract_and_save_pasted_proxies(raw_px_in)
                if saved_rel and tot_n > 0:
                    def_base = os.path.basename(saved_rel)
                    with self._lock:
                        self._last_pasted_proxy_file = saved_rel
                        self._last_pasted_proxy_ts = time.perf_counter()
                        self._active_proxy_spec = saved_rel
                        self._pending_proxy_rename = {
                            "saved_rel": saved_rel,
                            "tot_n": tot_n,
                            "cc_sum": cc_sum,
                            "in_wizard": True,
                        }
                        self._render_wizard_step_state(
                            wiz,
                            "proxy_name",
                            (
                                "📝 <b>Name Your Saved Proxy File</b>\n"
                                f"• 📦 <b>Proxies Saved:</b> <b>{tot_n}</b> (<code>{_tg_esc(cc_sum)}</code>)\n"
                                f"• 📄 <b>Default Name:</b> <code>{_tg_esc(def_base)}</code>\n\n"
                                "✍️ <b>Send a custom file name in chat</b> (e.g. <code>USA_Proxies</code>),\n"
                                "or tap <b>Use Default</b> / <b>Next ➡️</b>:"
                            ),
                            {
                                "inline_keyboard": [
                                    [{"text": f"✅ Use Default ({def_base})", "callback_data": "wiz:val:__DEFAULT_NAME__"}],
                                ]
                            },
                            default_next_val="__DEFAULT_NAME__",
                        )
                    self.render_screen(force_new=False)
                    return True
            data["raw_proxy"] = raw_px_in
            if data["raw_proxy"] != "none":
                self._active_proxy_spec = data["raw_proxy"]
            cur_ref = str(pf.get("raw_ref") or "auto")
            ref_kb = [[{"text": "🤖 Auto Social Referer", "callback_data": "wiz:val:auto"}]]
            if cur_ref != "auto":
                ref_kb.append([{"text": f"Keep: {short_url(cur_ref, 24)}", "callback_data": f"wiz:val:{cur_ref}"}])
            with self._lock:
                self._render_wizard_step_state(
                    wiz,
                    "referer",
                    (
                        f"🔗 <b>Referer Setup</b> (Proxy: <code>{_tg_esc(data['raw_proxy'])}</code>)\n\n"
                        "Tap <b>Auto Social Referer</b>, tap <b>Next ➡️</b>, or send custom Referer URL(s) in chat:"
                    ),
                    {"inline_keyboard": ref_kb},
                    default_next_val=cur_ref,
                )
            self.render_screen(force_new=False)
            return True

        if step == "proxy_save_choice":
            choice_sc = text.strip()
            raw_pasted = data.get("pending_pasted_proxies", "")
            tmp_rel = data.get("temp_proxy_rel", "")
            if choice_sc == "__SAVE_PERM__":
                if tmp_rel:
                    try:
                        abs_tmp = os.path.join(BASE_DIR, tmp_rel)
                        if os.path.isfile(abs_tmp):
                            os.remove(abs_tmp)
                    except Exception:
                        pass
                saved_rel, added_n, tot_n, cc_sum = extract_and_save_pasted_proxies(raw_pasted)
                if saved_rel and tot_n > 0:
                    def_base = os.path.basename(saved_rel)
                    with self._lock:
                        self._last_pasted_proxy_file = saved_rel
                        self._last_pasted_proxy_ts = time.perf_counter()
                        self._active_proxy_spec = saved_rel
                        self._pending_proxy_rename = {
                            "saved_rel": saved_rel,
                            "tot_n": tot_n,
                            "cc_sum": cc_sum,
                            "in_wizard": True,
                        }
                        self._render_wizard_step_state(
                            wiz,
                            "proxy_name",
                            (
                                "📝 <b>Name Your Saved Proxy File</b>\n"
                                f"• 📦 <b>Proxies Saved:</b> <b>{tot_n}</b> (<code>{_tg_esc(cc_sum)}</code>)\n"
                                f"• 📄 <b>Default Name:</b> <code>{_tg_esc(def_base)}</code>\n\n"
                                "✍️ <b>Send a custom file name in chat</b> (e.g. <code>USA_Proxies</code>),\n"
                                "or tap <b>Use Default</b> / <b>Next ➡️</b>:"
                            ),
                            {
                                "inline_keyboard": [
                                    [{"text": f"✅ Use Default ({def_base})", "callback_data": "wiz:val:__DEFAULT_NAME__"}],
                                ]
                            },
                            default_next_val="__DEFAULT_NAME__",
                        )
                    self.render_screen(force_new=False)
                    return True
            data["raw_proxy"] = tmp_rel or "none"
            data["temp_proxy_only"] = True
            cur_ref = str(pf.get("raw_ref") or "auto")
            ref_kb = [[{"text": "🤖 Auto Social Referer", "callback_data": "wiz:val:auto"}]]
            if cur_ref != "auto":
                ref_kb.append([{"text": f"Keep: {short_url(cur_ref, 24)}", "callback_data": f"wiz:val:{cur_ref}"}])
            with self._lock:
                self._render_wizard_step_state(
                    wiz,
                    "referer",
                    (
                        "🔗 <b>Referer Setup</b> (Temporary Proxy Active)\n\n"
                        "Tap <b>Auto Social Referer</b>, tap <b>Next ➡️</b>, or send custom Referer URL(s) in chat:"
                    ),
                    {"inline_keyboard": ref_kb},
                    default_next_val=cur_ref,
                )
            self.render_screen(force_new=False)
            return True

        if step == "proxy_name":
            first_ln_w = next((ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")), "")
            if first_ln_w and _looks_like_proxy_line(first_ln_w):
                with self._lock:
                    cur_target = (self._pending_proxy_rename or {}).get("saved_rel", "") or self._last_pasted_proxy_file
                saved_rel, added_n, tot_n, cc_sum = extract_and_save_pasted_proxies(text, append_to_file=cur_target)
                if saved_rel and tot_n > 0:
                    def_base = os.path.basename(saved_rel)
                    with self._lock:
                        self._last_pasted_proxy_file = saved_rel
                        self._last_pasted_proxy_ts = time.perf_counter()
                        self._active_proxy_spec = saved_rel
                        if isinstance(self._pending_proxy_rename, dict):
                            self._pending_proxy_rename.update({"saved_rel": saved_rel, "tot_n": tot_n, "cc_sum": cc_sum})
                        wiz["prompt_text"] = (
                            "📝 <b>Name Your Proxy File</b>\n"
                            f"• 📦 <b>Proxies Saved:</b> <b>{tot_n}</b> (<code>{_tg_esc(cc_sum)}</code>)\n"
                            f"• 📄 <b>Default Name:</b> <code>{_tg_esc(def_base)}</code>\n\n"
                            "✍️ <b>Send a custom file name in chat</b> (e.g. <code>Indonesia.id proxies</code>),\n"
                            "or tap <b>Use Default</b> / <b>Next ➡️</b>:"
                        )
                    self._send_ephemeral(f"➕ Added {added_n} more proxies (Total: {tot_n}).", ttl_sec=3.0)
                    self.render_screen(force_new=False)
                    return True
            with self._lock:
                ren_info = dict(self._pending_proxy_rename) if isinstance(self._pending_proxy_rename, dict) else {}
                self._pending_proxy_rename = None
            cur_rel = ren_info.get("saved_rel") or data.get("raw_proxy") or self._active_proxy_spec
            choice_nm = text.strip()
            if choice_nm and choice_nm != "__DEFAULT_NAME__":
                final_rel = rename_proxy_file_safe(cur_rel, choice_nm)
            else:
                final_rel = cur_rel
            data["raw_proxy"] = final_rel
            with self._lock:
                self._active_proxy_spec = final_rel
                self._last_pasted_proxy_file = final_rel
            self._send_ephemeral(f"✅ Proxy file ready: <code>{_tg_esc(final_rel)}</code>", ttl_sec=3.0)
            cur_ref = str(pf.get("raw_ref") or "auto")
            ref_kb = [[{"text": "🤖 Auto Social Referer", "callback_data": "wiz:val:auto"}]]
            if cur_ref != "auto":
                ref_kb.append([{"text": f"Keep: {short_url(cur_ref, 24)}", "callback_data": f"wiz:val:{cur_ref}"}])
            with self._lock:
                self._render_wizard_step_state(
                    wiz,
                    "referer",
                    (
                        f"🔗 <b>Referer Setup</b> (Proxy: <code>{_tg_esc(final_rel)}</code>)\n\n"
                        "Tap <b>Auto Social Referer</b>, tap <b>Next ➡️</b>, or send custom Referer URL(s) in chat:"
                    ),
                    {"inline_keyboard": ref_kb},
                    default_next_val=cur_ref,
                )
            self.render_screen(force_new=False)
            return True

        if step == "referer":
            data["raw_ref"] = text.strip() or "auto"
            is_prof_flow = bool(data.get("save_as_profile"))
            if data.get("edit_idx") is not None:
                kb_rows = [
                    [{"text": "💾 Save Profile Changes", "callback_data": "wiz:done:update"}],
                    [{"text": "💾 Save & Start Now", "callback_data": "wiz:done:update_run"}],
                ]
            elif is_prof_flow:
                kb_rows = [
                    [
                        {"text": "💾 Save Profile Only", "callback_data": "wiz:done:save_only"},
                        {"text": "▶️ Save & Start Now", "callback_data": "wiz:done:save"},
                    ],
                ]
            else:
                kb_rows = [
                    [
                        {"text": "▶️ Start Now", "callback_data": "wiz:done:run"},
                        {"text": "💾 Save & Start", "callback_data": "wiz:done:save"},
                    ],
                ]
            prof_line = f"• 📂 <b>Profile:</b> <code>{_tg_esc(data.get('prof_name', ''))}</code>\n" if is_prof_flow else ""
            steps_line = ""
            if data.get("type") == "funnel" and data.get("funnel_steps"):
                steps_line = f"• 🔀 <b>Steps ({len(data['funnel_steps'])}):</b> <code>{_tg_esc(' -> '.join(str(x).replace('click:', '', 1) for x in data['funnel_steps'])[:55])}</code>\n"
            with self._lock:
                self._render_wizard_step_state(
                    wiz,
                    "confirm",
                    (
                        f"✅ <b>{'Profile Summary' if is_prof_flow else 'Ready to Launch'}</b>\n"
                        f"{prof_line}"
                        f"• 🎯 <b>Mode:</b> {data['type'].upper()}\n"
                        f"{steps_line}"
                        f"• 🔗 <b>URL:</b> <code>{_tg_esc(short_url(data['url'], 38))}</code>\n"
                        f"• 🔢 <b>Hits:</b> {data['total']} | ⏱ <b>Delay:</b> {data['raw_delay']} | ⏳ <b>Dwell:</b> {data.get('final_dwell', '5-12')}\n"
                        f"• ⚡ <b>Workers:</b> {data['workers']} | 🌐 <b>Proxy:</b> <code>{_tg_esc(data['raw_proxy'])}</code> | 🧭 <b>Ref:</b> <code>{_tg_esc(short_url(data['raw_ref'], 22))}</code>"
                    ),
                    {"inline_keyboard": kb_rows},
                )
            self.render_screen(force_new=False)
            return True

        return False

    def _build_cfg_from_wizard(self, data):
        st = load_settings()
        ctype = data.get("type", "direct")
        tot = _safe_int(data.get("total", 10), 10, min_v=1)
        w_choice = 2 if _safe_int(data.get("workers", st["workers"]), st["workers"], min_v=1, max_v=2) >= 2 else 1
        d_choice = str(data.get("raw_delay") or DEFAULT_DELAY)
        dw_choice = str(data.get("final_dwell") or DEFAULT_FINAL_DWELL)
        pacer_dict = None
        if ctype == "burst":
            d_choice = "burst"
            pacer_dict = SmartBurstPacer(total_target=tot).to_dict()
        elif ctype == "schedule":
            d_choice = "schedule"
            cc = data.get("tz_cc", "US")
            tz_name = COUNTRY_LOCALES[cc][3] if cc in COUNTRY_LOCALES else "America/New_York"
            try:
                dur_sec = max(60.0, _to_seconds(data.get("tz_dur", "24h")))
            except Exception:
                dur_sec = 86400.0
            pacer_dict = TimezoneSchedulePacer(total_target=tot, duration_sec=dur_sec, tz_name=tz_name).to_dict()
        return _normalize_profile_cfg({
            "urls": [data.get("url", "https://example.com")],
            "smart_link_mode": (ctype == "smartlink"),
            "funnel_urls": data.get("funnel_steps") if ctype == "funnel" else None,
            "funnel_gap": data.get("funnel_gap", "2-5"),
            "final_dwell": dw_choice,
            "total": tot,
            "raw_delay": d_choice,
            "raw_proxy": data.get("raw_proxy") or self._active_proxy_spec or "none",
            "raw_ref": data.get("raw_ref") or "auto",
            "pacer": pacer_dict,
            "engine": st["engine"],
            "pw_headless": st["pw_headless"],
            "security_level": st["security_level"],
            "workers": w_choice,
            "traffic_source": st.get("traffic_source", "auto"),
        })

    def _ack_cb_async(self, cq_id, toast=""):
        if not cq_id or not self.tg:
            return
        threading.Thread(
            target=answer_telegram_callback,
            args=(self.tg["bot_token"], cq_id, toast),
            daemon=True,
        ).start()

    def _log_remote_event(self, msg_txt):
        # Keep terminal clean during active runs & remote commands; only surface critical conflict alerts
        if "conflict" in str(msg_txt or "").lower():
            with _UI_LOCK:
                print(f"\n  {C.YELLOW}{msg_txt}{C.RESET}", flush=True)

    def _run_github_update(self):
        """Apply an update in the background and show download progress in Telegram."""
        if not self.enabled:
            return
        msg_id = None
        try:
            msg_id = send_telegram_message(
                self.tg["bot_token"], self.tg["chat_id"],
                "⬇️ <b>Downloading update...</b>\\n<code>[░░░░░░░░░░] 0%</code>"
            )
            def _progress(percent, received, total):
                if not isinstance(msg_id, int):
                    return
                filled = max(0, min(10, int(percent / 10)))
                bar = "█" * filled + "░" * (10 - filled)
                label = f"{received / 1024 / 1024:.2f} MB"
                if total:
                    label += f" / {total / 1024 / 1024:.2f} MB"
                try:
                    edit_telegram_message(
                        self.tg["bot_token"], self.tg["chat_id"], msg_id,
                        f"⬇️ <b>Downloading update...</b>\\n<code>[{bar}] {percent}%</code>\\n{label}"
                    )
                except Exception:
                    pass
            ok_u, msg_u, target_path = download_and_apply_github_update(progress_callback=_progress)
            if ok_u:
                if isinstance(msg_id, int):
                    edit_telegram_message(self.tg["bot_token"], self.tg["chat_id"], msg_id, f"✅ <b>{_tg_esc(msg_u)}</b>\\nRestarting...")
                time.sleep(1.0)
                trigger_self_restart(target_path)
            else:
                if isinstance(msg_id, int):
                    edit_telegram_message(self.tg["bot_token"], self.tg["chat_id"], msg_id, f"⚠️ {_tg_esc(msg_u)}")
                self.render_screen(force_new=True)
        except Exception as ex:
            if isinstance(msg_id, int):
                try:
                    edit_telegram_message(self.tg["bot_token"], self.tg["chat_id"], msg_id, f"⚠️ Update failed: {_tg_esc(str(ex)[:160])}")
                except Exception:
                    pass

    def _handle_callback(self, cq):
        cq_id = str(cq.get("id") or "")
        data = (cq.get("data") or "").strip()
        msg_obj = cq.get("message") or {}
        clicked_mid = msg_obj.get("message_id")
        with self._lock:
            if cq_id and cq_id in self._seen_cq_ids:
                self._ack_cb_async(cq_id)
                return
            if cq_id:
                self._seen_cq_ids.add(cq_id)
                if len(self._seen_cq_ids) > 200:
                    self._seen_cq_ids.clear()
            if isinstance(clicked_mid, int) and self._panel_msg_id and clicked_mid != self._panel_msg_id:
                stale_mid = self._panel_msg_id
                self._panel_msg_id = clicked_mid
                _save_panel_msg_id(clicked_mid)
                threading.Thread(target=delete_telegram_message_safe, args=(self.tg["bot_token"], self.tg["chat_id"], stale_mid), daemon=True).start()

        toast_map = {
            "wiz:start:direct": "🎯 Direct URL Setup",
            "wiz:start:funnel": "🔀 Custom Funnel Setup",
            "nav:smart_sub": "⚡ Smart Mode",
            "nav:profiles": "📂 Profiles",
            "nav:settings": "⚙️ Settings",
            "nav:proxy_mgr": "🌐 Proxy Manager",
            "nav:main": "🏠 Main Menu",
            "wiz:back": "⬅️ Back to Menu",
        }
        from_uid = str((cq.get("from") or {}).get("id", "")).strip()
        if not self._check_rate_limit(from_uid or "user"):
            self._ack_cb_async(cq_id, "⏳ Please wait a moment")
            return
        self._ack_cb_async(cq_id, toast_map.get(data, "✓"))
        log_tg_audit(from_uid or "unknown", "callback", data)
        self._log_remote_event(f"Button tapped -> {data}")

        # Resume Yes / No
        if data == "res:yes":
            with self._lock:
                self._resume_decision = "yes"
                self._pending_yes = True
                self._screen = "running"
            self.render_screen()
            return
        if data == "res:no":
            with self._lock:
                self._resume_decision = "no"
                self._screen = "main"
            self.render_screen()
            return

        # Consecutive Error Recovery
        if data == "err:continue":
            with self._lock:
                self._err_recovery_choice = "continue"
                self._screen = "running"
            self.render_screen()
            return
        if data == "err:switch_http":
            with self._lock:
                self._err_recovery_choice = "switch_urllib"
                self._screen = "running"
            self.render_screen()
            return
        if data == "err:stop":
            with self._lock:
                self._err_recovery_choice = "stop"
                self._screen = "main"
            self.render_screen()
            return

        # Navigation & Dashboard Sections
        if data == "nav:main":
            with self._lock:
                self._wizard = None
                self._nav_history.clear()
                self._screen = "main"
                self._screen_kw = {}
                self._last_render_sig = ""
            self.render_screen()
            return
        if data == "nav:back":
            self._go_back_screen()
            self.render_screen()
            return
        if data == "nav:running_or_status":
            with self._lock:
                is_act = bool(self._runtime_snapshot.get("active"))
            if is_act:
                self._goto_screen("running")
            else:
                self._goto_screen("app_controls")
            self.render_screen()
            return
        if data == "nav:pc_info":
            self._goto_screen("pc_info", force_refresh=True)
            self.render_screen()
            return
        if data == "nav:cfg_overview":
            self._goto_screen("cfg_overview")
            self.render_screen()
            return
        if data == "nav:app_controls":
            self._goto_screen("app_controls")
            self.render_screen()
            return
        if data == "nav:logs_diag":
            self._goto_screen("logs_diag", page=0)
            self.render_screen()
            return
        if data == "nav:net_status":
            self._goto_screen("net_status")
            self.render_screen()
            return
        if data == "nav:last_summary":
            self._goto_screen("last_summary")
            self.render_screen()
            return
        if data == "sum:send_csv":
            with self._lock:
                sdata = dict(self._last_summary_data) if isinstance(self._last_summary_data, dict) else {}
            csv_p = sdata.get("csv_path") or ""
            if csv_p and os.path.isfile(csv_p):
                threading.Thread(
                    target=send_telegram_document,
                    args=(self.tg["bot_token"], self.tg["chat_id"], csv_p, f"📄 Session Click Log ({sdata.get('csv_filename', 'log.csv')})"),
                    daemon=True,
                ).start()
                self._send_ephemeral("📤 Sending session CSV log...", ttl_sec=2.5)
            else:
                self._send_ephemeral("⚠️ CSV log file not found for last session.", ttl_sec=3.0)
            return
        if data == "nav:help_cmds":
            self._goto_screen("help_cmds")
            self.render_screen()
            return
        if data == "dash:refresh_main":
            with self._lock:
                self._last_render_sig = ""
            self.render_screen(force_new=False)
            return
        if data == "dash:refresh_pc":
            with self._lock:
                self._screen = "pc_info"
                self._screen_kw = {"force_refresh": True}
                self._last_render_sig = ""
            self.render_screen(force_new=False)
            return
        if data == "dash:refresh_cfg":
            with self._lock:
                self._screen = "cfg_overview"
                self._last_render_sig = ""
            self.render_screen(force_new=False)
            return
        if data == "dash:refresh_net":
            with self._lock:
                self._screen = "net_status"
                self._last_render_sig = ""
            self.render_screen(force_new=False)
            return
        if data == "ctrl:rerun_ask":
            self._goto_screen("ctrl_confirm", action="rerun")
            self.render_screen()
            return
        if data == "ctrl:clear_resume_ask":
            self._goto_screen("ctrl_confirm", action="clear_resume")
            self.render_screen()
            return
        if data.startswith("ctrl:exec:"):
            act_code = data.split(":", 2)[-1]
            if act_code == "rerun":
                lc = load_last_config()
                if not lc:
                    self._send_ephemeral("⚠️ No previous configuration found.", ttl_sec=3.0)
                    self._goto_screen("app_controls")
                    self.render_screen()
                    return
                if self._active_proxy_spec and self._active_proxy_spec != "none":
                    lc["raw_proxy"] = self._active_proxy_spec
                self.queue_launch_cfg(lc)
                with self._lock:
                    self._screen = "running"
                self.render_screen()
                return
            if act_code == "clear_resume":
                clear_resume_state()
                self._send_ephemeral("✅ Saved resume state cleared.", ttl_sec=3.0)
                self._goto_screen("app_controls")
                self.render_screen()
                return
        if data.startswith("diag:page:"):
            pg = _safe_int(data.split(":")[-1], 0, min_v=0)
            with self._lock:
                self._screen = "logs_diag"
                self._screen_kw = {"page": pg}
                self._last_render_sig = ""
            self.render_screen(force_new=False)
            return
        if data == "diag:send_traffic":
            if os.path.isfile(TRAFFIC_LOG_FILE):
                threading.Thread(
                    target=send_telegram_document,
                    args=(self.tg["bot_token"], self.tg["chat_id"], TRAFFIC_LOG_FILE, "📜 Traffic Engine Log"),
                    daemon=True,
                ).start()
                self._send_ephemeral("📤 Sending traffic.log...", ttl_sec=2.5)
            else:
                self._send_ephemeral("⚠️ traffic.log is empty right now.", ttl_sec=3.0)
            return
        if data == "diag:send_audit":
            if os.path.isfile(AUDIT_LOG_FILE):
                threading.Thread(
                    target=send_telegram_document,
                    args=(self.tg["bot_token"], self.tg["chat_id"], AUDIT_LOG_FILE, "🛡️ Telegram Security Audit Log"),
                    daemon=True,
                ).start()
                self._send_ephemeral("📤 Sending tg_audit.log...", ttl_sec=2.5)
            else:
                self._send_ephemeral("⚠️ tg_audit.log is empty right now.", ttl_sec=3.0)
            return
        if data == "nav:running":
            with self._lock:
                self._screen = "running"
            self.render_screen()
            return
        if data == "nav:settings":
            with self._lock:
                self._screen = "settings"
            self.render_screen()
            return
        if data == "nav:back_from_settings":
            with self._lock:
                self._screen = "running" if self._runtime_snapshot.get("active") else "main"
            self.render_screen()
            return
        if data == "nav:set_social":
            with self._lock:
                self._screen = "set_social"
            self.render_screen()
            return
        if data == "nav:pw_setup":
            with self._lock:
                self._screen = "pw_setup"
            self.render_screen()
            return
        if data == "nav:smart_sub":
            with self._lock:
                self._screen = "smart_sub"
            self.render_screen()
            return
        if data == "nav:profiles":
            with self._lock:
                self._screen = "profiles"
            self.render_screen()
            return
        if data == "nav:proxy_mgr":
            with self._lock:
                self._screen = "proxy_mgr"
            self.render_screen()
            return
        if data == "nav:back_from_proxy":
            with self._lock:
                self._screen = "running" if self._runtime_snapshot.get("active") else "main"
            self.render_screen()
            return

        # Proxy Manager actions
        if data == "px:check":
            px_spec = self._active_proxy_spec or find_default_proxy_file()
            if not px_spec or px_spec == "none":
                self._send_ephemeral("⚠️ No proxy file/IP active to check.", ttl_sec=4.0)
                return
            self._send_ephemeral(f"🩺 Checking proxies in <code>{_tg_esc(px_spec)}</code>...", ttl_sec=4.0)
            def _bg_px_check(spec_val):
                rep = run_proxy_health_check(spec_val, timeout=6.0, max_workers=6)
                tot = rep.get("total", 0)
                live_n = rep.get("live_count", 0)
                dead_n = rep.get("dead_count", 0)
                avg_ms = rep.get("avg_ms", 0.0)
                sample_lines = []
                for item in (rep.get("results") or [])[:8]:
                    st_ic = "✅" if item["ok"] else "❌"
                    sample_lines.append(f"{st_ic} <code>{_tg_esc(item['masked'])}</code> ({item.get('country','?')}, {item.get('ms',0)}ms)")
                body_extra = ("\n" + "\n".join(sample_lines)) if sample_lines else ""
                summary_msg = (
                    f"🩺 <b>Proxy Check: <code>{_tg_esc(spec_val)}</code></b>\n"
                    f"• ✅ <b>Live:</b> {live_n}   ❌ <b>Dead:</b> {dead_n}   📊 <b>Total:</b> {tot}\n"
                    f"• ⚡ <b>Avg Latency:</b> {avg_ms}ms"
                    f"{body_extra}"
                )
                send_telegram_message(self.tg["bot_token"], self.tg["chat_id"], summary_msg)
            threading.Thread(target=_bg_px_check, args=(px_spec,), daemon=True).start()
            return
        if data == "px:none":
            with self._lock:
                self._active_proxy_spec = "none"
                self._screen = "running" if self._runtime_snapshot.get("active") else "main"
            lc = load_last_config()
            if lc:
                lc["raw_proxy"] = "none"
                save_last_config(lc)
            self.render_screen()
            return
        if data == "px:new_batch":
            with self._lock:
                self._last_pasted_proxy_file = ""
                self._last_pasted_proxy_ts = 0.0
                self._pending_proxy_rename = None
            self._send_ephemeral("🆕 Ready! Paste your new proxy list in chat now — then you can name the file.", ttl_sec=4.5)
            return
        if data == "px:paste_more_hint":
            self._send_ephemeral("📋 Paste the remaining proxy lines now — they will be added to this same file!", ttl_sec=4.0)
            return
        if data == "px:name_default":
            with self._lock:
                ren_info = dict(self._pending_proxy_rename) if isinstance(self._pending_proxy_rename, dict) else {}
                self._pending_proxy_rename = None
                final_rel = ren_info.get("saved_rel") or self._active_proxy_spec
                self._active_proxy_spec = final_rel
                self._screen = "running" if self._runtime_snapshot.get("active") else "proxy_mgr"
            lc = load_last_config()
            if lc:
                lc["raw_proxy"] = final_rel
                save_last_config(lc)
            self._send_ephemeral(f"✅ Saved with default name: <code>{_tg_esc(final_rel)}</code>", ttl_sec=3.5)
            self.render_screen()
            return
        if data.startswith("px:select:"):
            idx = _safe_int(data.split(":")[-1], 0)
            files = scan_termux_txt_files()
            if 0 <= idx < len(files):
                item = files[idx]
                rel_p = os.path.relpath(item["path"], BASE_DIR).replace("\\", "/")
                with self._lock:
                    self._selected_proxy_file = rel_p
                    self._screen = "proxy_region"
                    self._screen_kw = {"fname": rel_p}
                self.render_screen()
            return
        if data == "px:del_ask":
            with self._lock:
                target_f = self._selected_proxy_file or self._screen_kw.get("fname", "")
                if not target_f:
                    return
                self._screen = "proxy_del_confirm"
                self._screen_kw = {"fname": target_f}
            self.render_screen()
            return
        if data == "px:del_cancel":
            with self._lock:
                target_f = self._selected_proxy_file or self._screen_kw.get("fname", "")
                self._screen = "proxy_region" if target_f else "proxy_mgr"
                self._screen_kw = {"fname": target_f} if target_f else {}
            self.render_screen()
            return
        if data == "px:del_yes":
            with self._lock:
                target_f = self._selected_proxy_file or self._screen_kw.get("fname", "")
                self._selected_proxy_file = ""
            ok_del, del_rel = delete_proxy_file_safe(target_f)
            if ok_del:
                with self._lock:
                    cur_act = self._active_proxy_spec
                    cur_base = cur_act.split("@", 1)[0] if "@" in cur_act else cur_act
                    if os.path.normpath(cur_base) == os.path.normpath(del_rel):
                        next_def = find_default_proxy_file()
                        self._active_proxy_spec = next_def
                        lc = load_last_config()
                        if lc:
                            lc["raw_proxy"] = next_def
                            save_last_config(lc)
                    if os.path.normpath(self._last_pasted_proxy_file or "") == os.path.normpath(del_rel):
                        self._last_pasted_proxy_file = ""
                        self._last_pasted_proxy_ts = 0.0
                    self._screen = "proxy_mgr"
                    self._screen_kw = {}
                self._send_ephemeral(f"🗑️ Deleted proxy file: <code>{_tg_esc(del_rel)}</code>", ttl_sec=3.5)
            else:
                with self._lock:
                    self._screen = "proxy_mgr"
                    self._screen_kw = {}
                self._send_ephemeral("⚠️ Could not delete proxy file.", ttl_sec=3.0)
            self.render_screen()
            return
        if data.startswith("px:apply:"):
            payload = data.split(":", 2)[-1]
            fname, reg = payload.split("|", 1)
            spec = fname if reg == "ALL" else f"{fname}@{reg}"
            with self._lock:
                self._active_proxy_spec = spec
                self._screen = "running" if self._runtime_snapshot.get("active") else "main"
            lc = load_last_config()
            if lc:
                lc["raw_proxy"] = spec
                save_last_config(lc)
            self._send_ephemeral(f"🌐 Proxy set: <code>{_tg_esc(spec)}</code>", ttl_sec=3.0)
            self.render_screen()
            return

        # PW Auto-install trigger
        if data == "nav:gh_update":
            self._goto_screen("gh_update")
            self.render_screen()
            return
        if data == "gh:check":
            self._send_ephemeral("🔍 Checking for updates...", ttl_sec=2.5)
            res_c = check_github_update_available()
            self._goto_screen("gh_update", chk_res=res_c)
            self.render_screen(force_new=True)
            return
        if data == "gh:apply":
            with self._lock:
                self._screen = "gh_update"
                self._screen_kw = {"chk_res": check_github_update_available()}
            self.render_screen(force_new=True)
            threading.Thread(target=self._run_github_update, daemon=True).start()
            return
        if data == "pw:install":
            self._send_ephemeral("⏳ Installing Playwright & Chromium in background...", ttl_sec=5.0)
            def _bg_pw():
                auto_install_playwright()
                self.render_screen(force_new=True)
            threading.Thread(target=_bg_pw, daemon=True).start()
            return

        # Running controls
        if data == "run:pause":
            with self._lock:
                self._screen = "running"
            self.pause()
            return
        if data == "run:resume":
            with self._lock:
                self._screen = "running"
            self.resume()
            return
        if data == "run:status":
            with self._lock:
                self._screen = "running"
            self.render_screen(force_new=True)
            return
        if data in ("run:stop_ask", "run:stop_soft", "run:stop_force", "run:stop_instant"):
            with self._lock:
                self._pending_updates["stop_requested"] = True
                self._pending_launch_cfg = None
                self._wizard = None
                self._screen = "main"
                self._last_render_sig = ""
                self._runtime_snapshot["active"] = False
                self._runtime_snapshot["status_text"] = "Stopped — Ready for New Setup"
            self._pause_ev.clear()
            self._force_stop_ev.set()
            clear_resume_state()
            self._send_ephemeral("🛑 Full Stop done! Ready for a fresh setup.", ttl_sec=2.5)
            self.render_screen(force_new=True)
            return

        # Settings actions
        if data == "set:engine":
            st = load_settings()
            st["engine"] = "urllib" if st["engine"] == "playwright" else "playwright"
            save_settings(st)
            self.render_screen()
            return
        if data == "set:security":
            st = load_settings()
            order = ["light", "medium", "high"]
            cur = str(st["security_level"]).lower()
            nxt = order[(order.index(cur) + 1) % 3] if cur in order else "medium"
            st["security_level"] = nxt
            save_settings(st)
            with self._lock:
                self._pending_updates["security_level"] = nxt
            self.render_screen()
            return
        if data == "set:display":
            st = load_settings()
            new_h = not bool(st["pw_headless"])
            st["pw_headless"] = new_h
            save_settings(st)
            with self._lock:
                if self._runtime_snapshot.get("active"):
                    self._pending_updates["deferred_pw_headless"] = new_h
                    self._runtime_snapshot["status_text"] = f"Display -> {'Headless' if new_h else 'Visible'} (applies from next hit)"
                else:
                    self._pending_updates["pw_headless"] = new_h
            self.render_screen()
            return
        if data == "set:workers":
            st = load_settings()
            nxt_w = 2 if _safe_int(st["workers"], 1) == 1 else 1
            st["workers"] = nxt_w
            save_settings(st)
            with self._lock:
                self._pending_updates["workers"] = nxt_w
            self.render_screen()
            return
        if data == "soc:auto":
            st = load_settings()
            st["traffic_source"] = "auto"
            save_settings(st)
            with self._lock:
                self._pending_updates["traffic_source"] = "auto"
            self.render_screen()
            return
        if data.startswith("soc_tog:"):
            app_name = data.split(":", 1)[1]
            st = load_settings()
            cur = _normalize_source_choice(st.get("traffic_source", "auto"))
            cur_list = [] if cur == "auto" else list(cur)
            if app_name in cur_list:
                cur_list.remove(app_name)
            else:
                cur_list.append(app_name)
            new_src = cur_list if cur_list else "auto"
            st["traffic_source"] = new_src
            save_settings(st)
            with self._lock:
                self._pending_updates["traffic_source"] = new_src
            self.render_screen()
            return

        # Profiles sub-menu
        if data == "prof:new":
            self._start_wizard("direct", save_as_profile=True)
            return
        if data.startswith("prof:edit:"):
            idx = _safe_int(data.split(":")[-1], 0)
            profs = load_profiles()
            if 0 <= idx < len(profs):
                p = profs[idx]
                draft = _normalize_profile_cfg(p["cfg"])
                draft["prof_name"] = p["name"]
                if draft.get("funnel_urls") and len(draft.get("funnel_urls")) >= 2:
                    orig_m = f"Multi-Step Funnel ({len(draft['funnel_urls'])} Steps)"
                elif isinstance(draft.get("pacer"), dict):
                    orig_m = f"Smart Mode ({str(draft['pacer'].get('type', 'burst')).upper()})"
                else:
                    orig_m = "Direct URL"
                with self._lock:
                    self._wizard = None
                    self._screen = "profile_edit_hub"
                    self._screen_kw = {"idx": idx, "draft": draft, "orig_mode": orig_m}
                    self._last_render_sig = ""
                self.render_screen()
            return

        if data.startswith("ped:"):
            parts_ed = data.split(":")
            action_ed = parts_ed[1] if len(parts_ed) > 1 else ""
            idx = _safe_int(parts_ed[2], 0, min_v=0) if len(parts_ed) > 2 else 0
            with self._lock:
                cur_kw = dict(self._screen_kw or {})
                draft = dict(cur_kw.get("draft") or {})
                orig_m = cur_kw.get("orig_mode", "Direct URL")
            if not draft:
                profs = load_profiles()
                if 0 <= idx < len(profs):
                    draft = _normalize_profile_cfg(profs[idx]["cfg"])
                    draft["prof_name"] = profs[idx]["name"]

            if action_ed == "hub":
                with self._lock:
                    self._screen = "profile_edit_hub"
                    self._screen_kw = {"idx": idx, "draft": draft, "orig_mode": orig_m}
                    self._last_render_sig = ""
                self.render_screen()
                return

            if action_ed == "fld" and len(parts_ed) >= 4:
                fld = parts_ed[3]
                with self._lock:
                    self._screen = "profile_edit_field"
                    self._screen_kw = {"idx": idx, "field": fld, "draft": draft, "orig_mode": orig_m}
                    self._last_render_sig = ""
                self.render_screen()
                return

            if action_ed == "step" and len(parts_ed) >= 4:
                s_idx = _safe_int(parts_ed[3], 0, min_v=0)
                with self._lock:
                    self._screen = "profile_edit_field"
                    self._screen_kw = {"idx": idx, "field": "step_item", "step_idx": s_idx, "draft": draft, "orig_mode": orig_m}
                    self._last_render_sig = ""
                self.render_screen()
                return

            if action_ed == "add_step":
                f_list = list(draft.get("funnel_urls") or [(draft.get("urls") or ["https://example.com"])[0]])
                if len(f_list) < 10:
                    f_list.append("auto")
                    draft["funnel_urls"] = f_list
                new_s_idx = len(f_list) - 1
                with self._lock:
                    self._screen = "profile_edit_field"
                    self._screen_kw = {"idx": idx, "field": "step_item", "step_idx": new_s_idx, "draft": draft, "orig_mode": orig_m}
                    self._last_render_sig = ""
                self.render_screen()
                return

            if action_ed == "del_step" and len(parts_ed) >= 4:
                s_idx = _safe_int(parts_ed[3], 0, min_v=0)
                f_list = list(draft.get("funnel_urls") or [])
                if 0 < s_idx < len(f_list) and len(f_list) > 2:
                    f_list.pop(s_idx)
                    draft["funnel_urls"] = f_list
                with self._lock:
                    self._screen = "profile_edit_hub"
                    self._screen_kw = {"idx": idx, "draft": draft, "orig_mode": orig_m}
                    self._last_render_sig = ""
                self.render_screen()
                return

            if action_ed == "set" and len(parts_ed) >= 5:
                fld = parts_ed[3]
                val = ":".join(parts_ed[4:])
                if fld == "mode":
                    if val == "funnel":
                        base_u = (draft.get("urls") or ["https://example.com"])[0]
                        if not draft.get("funnel_urls") or len(draft.get("funnel_urls")) < 2:
                            draft["funnel_urls"] = [base_u, "auto"]
                        draft["pacer"] = None
                    elif val == "burst":
                        draft["funnel_urls"] = None
                        draft["raw_delay"] = "burst"
                        draft["pacer"] = SmartBurstPacer(total_target=_safe_int(draft.get("total", 10), 10, min_v=1)).to_dict()
                    elif val == "schedule":
                        draft["funnel_urls"] = None
                        draft["raw_delay"] = "schedule"
                        draft["pacer"] = TimezoneSchedulePacer(total_target=_safe_int(draft.get("total", 10), 10, min_v=1), duration_sec=86400.0, tz_name="America/New_York").to_dict()
                    else:
                        draft["funnel_urls"] = None
                        draft["pacer"] = None
                        if draft.get("raw_delay") in ("burst", "schedule"):
                            draft["raw_delay"] = DEFAULT_DELAY
                elif fld == "workers":
                    draft["workers"] = 2 if _safe_int(val, 1) >= 2 else 1
                elif fld == "total":
                    draft["total"] = _safe_int(val, 10, min_v=1, max_v=10000)
                else:
                    draft[fld] = val
                with self._lock:
                    self._screen = "profile_edit_hub"
                    self._screen_kw = {"idx": idx, "draft": draft, "orig_mode": orig_m}
                    self._last_render_sig = ""
                self.render_screen()
                return

            if action_ed == "set_step" and len(parts_ed) >= 5:
                s_idx = _safe_int(parts_ed[3], 0, min_v=0)
                val = ":".join(parts_ed[4:])
                f_list = list(draft.get("funnel_urls") or [])
                if 0 <= s_idx < len(f_list):
                    f_list[s_idx] = val if s_idx == 0 else (_classify_step_input(val) or "auto")
                    draft["funnel_urls"] = f_list
                    if s_idx == 0:
                        draft["urls"] = [f_list[0]]
                with self._lock:
                    self._screen = "profile_edit_hub"
                    self._screen_kw = {"idx": idx, "draft": draft, "orig_mode": orig_m}
                    self._last_render_sig = ""
                self.render_screen()
                return

            if action_ed in ("save", "save_run"):
                profs = load_profiles()
                if 0 <= idx < len(profs):
                    new_name = str(draft.get("prof_name") or profs[idx]["name"]).strip()
                    clean_cfg = _normalize_profile_cfg(draft)
                    profs[idx]["name"] = new_name
                    profs[idx]["cfg"] = clean_cfg
                    save_profiles(profs)
                    if action_ed == "save_run":
                        self.queue_launch_cfg(clean_cfg)
                        with self._lock:
                            self._screen = "running"
                            self._screen_kw = {}
                            self._last_render_sig = ""
                        self.render_screen()
                        return
                    self._send_ephemeral(f"✅ Profile '{new_name}' saved!", ttl_sec=3.0)
                    with self._lock:
                        self._screen = "profile_detail"
                        self._screen_kw = {"idx": idx}
                        self._last_render_sig = ""
                    self.render_screen()
                return
        if data.startswith("prof:open:"):
            idx = _safe_int(data.split(":")[-1], 0)
            with self._lock:
                self._screen = "profile_detail"
                self._screen_kw = {"idx": idx}
            self.render_screen()
            return
        if data.startswith("prof:run:"):
            idx = _safe_int(data.split(":")[-1], -1)
            profs = load_profiles()
            if 0 <= idx < len(profs):
                rc = dict(profs[idx]["cfg"])
                if self._active_proxy_spec and self._active_proxy_spec != "none":
                    rc["raw_proxy"] = self._active_proxy_spec
                self.queue_launch_cfg(rc)
                with self._lock:
                    self._screen = "running"
                self.render_screen()
            return
        if data.startswith("prof:del_ask:"):
            idx = _safe_int(data.split(":")[-1], 0)
            with self._lock:
                self._screen = "profile_del_confirm"
                self._screen_kw = {"idx": idx}
            self.render_screen()
            return
        if data.startswith("prof:del_yes:"):
            idx = _safe_int(data.split(":")[-1], -1)
            profs = load_profiles()
            if 0 <= idx < len(profs):
                profs.pop(idx)
                save_profiles(profs)
            with self._lock:
                self._screen = "profiles"
            self.render_screen()
            return

        # Re-run Last
        if data == "menu:rerun":
            lc = load_last_config()
            if lc:
                if self._active_proxy_spec and self._active_proxy_spec != "none":
                    lc["raw_proxy"] = self._active_proxy_spec
                self.queue_launch_cfg(lc)
                with self._lock:
                    self._screen = "running"
                self.render_screen()
            return

        # Wizard steps
        if data.startswith("wiz:start:"):
            m_type = data.split(":")[-1]
            self._start_wizard(m_type)
            return
        if data == "wiz:back":
            self._wizard_go_back()
            return
        if data == "wiz:next":
            self._wizard_go_next()
            return
        if data.startswith("wiz:val:"):
            val = data.split(":", 2)[-1]
            self._advance_wizard_text(val)
            return
        if data.startswith("wiz:done:"):
            act = data.split(":")[-1]
            with self._lock:
                wiz = self._wizard
                self._wizard = None
            if wiz and wiz.get("data"):
                cfg = self._build_cfg_from_wizard(wiz["data"])
                edit_idx = wiz["data"].get("edit_idx")
                pname = wiz["data"].get("prof_name") or f"{wiz['data'].get('type', 'Run').title()}-{random.randint(100, 999)}"
                if act in ("update", "update_run") and isinstance(edit_idx, int):
                    profs = load_profiles()
                    if 0 <= edit_idx < len(profs):
                        profs[edit_idx]["name"] = pname
                        profs[edit_idx]["cfg"] = cfg
                        save_profiles(profs)
                    if act == "update":
                        self._send_ephemeral(f"✅ Profile '{pname}' updated!", ttl_sec=3.0)
                        with self._lock:
                            self._screen = "profiles"
                        self.render_screen()
                        return
                    self.queue_launch_cfg(cfg)
                    with self._lock:
                        self._screen = "running"
                    self.render_screen()
                    return
                if act in ("save", "save_only") or wiz["data"].get("save_as_profile"):
                    profs = load_profiles()
                    profs.append({"name": pname, "cfg": cfg})
                    save_profiles(profs)
                    if act == "save_only":
                        self._send_ephemeral(f"✅ Profile '{pname}' saved!", ttl_sec=3.0)
                        with self._lock:
                            self._screen = "profiles"
                        self.render_screen()
                        return
                self.queue_launch_cfg(cfg)
                with self._lock:
                    self._screen = "running"
                self.render_screen()
            return

    def _handle_command_text(self, raw_text):
        txt = (raw_text or "").strip()
        if not txt:
            return
        low = txt.lower()
        with self._lock:
            in_wiz = (self._screen == "wizard" and self._wizard is not None)
            wiz_step = self._wizard.get("step") if in_wiz else ""
            in_prof_edit = (self._screen == "profile_edit_field")
            pe_kw = dict(self._screen_kw or {}) if in_prof_edit else {}

        if in_prof_edit and not low.startswith("/"):
            idx = _safe_int(pe_kw.get("idx", 0), 0, min_v=0)
            fld = str(pe_kw.get("field") or "")
            draft = dict(pe_kw.get("draft") or {})
            orig_m = pe_kw.get("orig_mode", "Direct URL")
            if fld == "name":
                draft["prof_name"] = txt.strip() or draft.get("prof_name") or f"Profile-{idx+1}"
            elif fld == "url":
                u_val = txt.strip()
                if u_val:
                    u_full = u_val if u_val.startswith(("http://", "https://")) else "https://" + u_val
                    draft["urls"] = [u_full]
                    if draft.get("funnel_urls"):
                        f_l = list(draft["funnel_urls"])
                        f_l[0] = u_full
                        draft["funnel_urls"] = f_l
            elif fld == "step_item":
                s_idx = _safe_int(pe_kw.get("step_idx", 0), 0, min_v=0)
                f_l = list(draft.get("funnel_urls") or [])
                if 0 <= s_idx < len(f_l):
                    if s_idx == 0:
                        u_full = txt.strip() if txt.strip().startswith(("http://", "https://")) else "https://" + txt.strip()
                        f_l[0] = u_full
                        draft["urls"] = [u_full]
                    else:
                        f_l[s_idx] = _classify_step_input(txt.strip()) or "auto"
                    draft["funnel_urls"] = f_l
            elif fld == "total":
                draft["total"] = _safe_int(txt, draft.get("total", 10), min_v=1, max_v=10000)
            elif fld == "workers":
                draft["workers"] = 2 if _safe_int(txt, 1, min_v=1, max_v=2) >= 2 else 1
            elif fld == "raw_proxy":
                raw_px_in = txt.strip() or "none"
                clean_chk = raw_px_in.split("@", 1)[0].strip() if "@" in raw_px_in else raw_px_in
                is_ex = clean_chk.lower() != "none" and (os.path.isfile(clean_chk) or os.path.isfile(os.path.join(BASE_DIR, clean_chk)))
                if raw_px_in.lower() != "none" and not is_ex:
                    saved_rel, _, tot_n, _ = extract_and_save_pasted_proxies(raw_px_in)
                    if saved_rel and tot_n > 0:
                        draft["raw_proxy"] = saved_rel
                        self._send_ephemeral(f"✅ Saved {tot_n} proxies to {saved_rel}", ttl_sec=3.0)
                    else:
                        draft["raw_proxy"] = raw_px_in
                else:
                    draft["raw_proxy"] = raw_px_in
            elif fld in ("raw_delay", "final_dwell", "funnel_gap", "raw_ref"):
                draft[fld] = txt.strip() or draft.get(fld, "")

            with self._lock:
                self._screen = "profile_edit_hub"
                self._screen_kw = {"idx": idx, "draft": draft, "orig_mode": orig_m}
                self._last_render_sig = ""
            self.render_screen(force_new=False)
            return

        if in_wiz and not low.startswith("/"):
            self._advance_wizard_text(txt)
            return

        # Handle pending proxy file rename outside wizard (e.g. user pasted proxies in chat and now typed "Indonesia.id proxies")
        with self._lock:
            has_pending_rename = isinstance(self._pending_proxy_rename, dict) and self._screen == "proxy_name_prompt"
        if has_pending_rename and not low.startswith("/"):
            first_line_chk = next((ln.strip() for ln in txt.splitlines() if ln.strip() and not ln.strip().startswith("#")), "")
            if first_line_chk and _looks_like_proxy_line(first_line_chk):
                with self._lock:
                    cur_target = self._pending_proxy_rename.get("saved_rel", "")
                saved_rel, added_n, tot_n, cc_sum = extract_and_save_pasted_proxies(txt, append_to_file=cur_target)
                if saved_rel and tot_n > 0:
                    with self._lock:
                        self._last_pasted_proxy_file = saved_rel
                        self._last_pasted_proxy_ts = time.perf_counter()
                        self._active_proxy_spec = saved_rel
                        self._pending_proxy_rename.update({"saved_rel": saved_rel, "tot_n": tot_n, "cc_sum": cc_sum})
                        self._screen_kw = {
                            "saved_rel": saved_rel,
                            "tot_n": tot_n,
                            "cc_sum": cc_sum,
                            "default_label": os.path.basename(saved_rel),
                            "in_wizard": False,
                        }
                        self._last_render_sig = ""
                    self._send_ephemeral(f"➕ Added {added_n} more proxies (Total: {tot_n}). Now send file name or tap Use Default.", ttl_sec=3.5)
                    self.render_screen(force_new=False)
                    return

            with self._lock:
                ren_info = dict(self._pending_proxy_rename)
                self._pending_proxy_rename = None
            old_rel = ren_info.get("saved_rel", "")
            final_rel = rename_proxy_file_safe(old_rel, txt)
            with self._lock:
                self._active_proxy_spec = final_rel
                self._last_pasted_proxy_file = final_rel
                self._last_pasted_proxy_ts = time.perf_counter()
                self._screen = "running" if self._runtime_snapshot.get("active") else "proxy_mgr"
                self._last_render_sig = ""
            lc = load_last_config()
            if lc:
                lc["raw_proxy"] = final_rel
                save_last_config(lc)
            self._send_ephemeral(
                f"✅ <b>Saved & Activated:</b> <code>{_tg_esc(final_rel)}</code> ({ren_info.get('tot_n', 0)} proxies)",
                ttl_sec=4.0,
            )
            self.render_screen(force_new=False)
            return

        # Global Smart Proxy Paste Detector: if user pastes 1 or 1000+ proxies anywhere in chat (outside URL step),
        # save into `proxies/` folder and ask user for a custom file name (or Use Default)!
        if not low.startswith("/") and wiz_step not in ("url", "funnel_item", "referer", "proxy", "proxy_name", "proxy_save_choice"):
            first_non_empty = next((ln.strip() for ln in txt.splitlines() if ln.strip() and not ln.strip().startswith("#")), "")
            if first_non_empty and _looks_like_proxy_line(first_non_empty):
                now_ts = time.perf_counter()
                with self._lock:
                    append_target = self._last_pasted_proxy_file if (self._last_pasted_proxy_file and (now_ts - self._last_pasted_proxy_ts) <= 90.0) else ""
                saved_rel, added_n, tot_n, cc_sum = extract_and_save_pasted_proxies(txt, append_to_file=append_target)
                if saved_rel and tot_n > 0:
                    def_base = os.path.basename(saved_rel)
                    with self._lock:
                        self._last_pasted_proxy_file = saved_rel
                        self._last_pasted_proxy_ts = now_ts
                        self._active_proxy_spec = saved_rel
                        self._pending_proxy_rename = {
                            "saved_rel": saved_rel,
                            "tot_n": tot_n,
                            "cc_sum": cc_sum,
                            "in_wizard": False,
                        }
                        self._screen = "proxy_name_prompt"
                        self._screen_kw = {
                            "saved_rel": saved_rel,
                            "tot_n": tot_n,
                            "cc_sum": cc_sum,
                            "default_label": def_base,
                            "in_wizard": False,
                        }
                        self._last_render_sig = ""
                    lc = load_last_config()
                    if lc:
                        lc["raw_proxy"] = saved_rel
                        save_last_config(lc)
                    self.render_screen(force_new=False)
                    return
        if low in ("/start", "/menu", "menu", "📋 menu", "🎛️ control center", "/reset", "reset", "🔄 reset"):
            with self._lock:
                self._wizard = None
                self._nav_history.clear()
                self._last_render_sig = ""
                self._screen = "running" if self._runtime_snapshot.get("active") else "main"
            self.render_screen(force_new=False)
        elif low in ("/status", "status", "📊 status", "📊 live status"):
            with self._lock:
                self._last_render_sig = ""
                self._screen = "running" if self._runtime_snapshot.get("active") else "app_controls"
            self.render_screen(force_new=False)
        elif low in ("/settings", "settings", "⚙️ settings"):
            self._goto_screen("settings")
            self.render_screen(force_new=False)
        elif low in ("/pc", "pc", "💻 pc info"):
            self._goto_screen("pc_info", force_refresh=True)
            self.render_screen(force_new=False)
        elif low in ("/config", "config", "⚙️ config"):
            self._goto_screen("cfg_overview")
            self.render_screen(force_new=False)
        elif low in ("/network", "network", "🌐 network"):
            self._goto_screen("net_status")
            self.render_screen(force_new=False)
        elif low in ("/logs", "logs", "📜 logs"):
            self._goto_screen("logs_diag", page=0)
            self.render_screen(force_new=False)
        elif low in ("/summary", "summary", "📋 summary", "📋 last summary"):
            self._goto_screen("last_summary")
            self.render_screen(force_new=False)
        elif low in ("/help", "help", "❓ help"):
            self._goto_screen("help_cmds")
            self.render_screen(force_new=False)
        elif low in ("/pause", "pause", "⏸️ pause"):
            with self._lock:
                self._screen = "running"
            self.pause()
        elif low in ("/resume", "resume", "▶️ resume"):
            with self._lock:
                self._screen = "running"
            self.resume()
        elif low in ("/stop", "stop", "⏸️ stop"):
            with self._lock:
                self._pending_updates["stop_requested"] = True
                self._pending_launch_cfg = None
                self._wizard = None
                self._force_stop_ev.set()
                self._pause_ev.clear()
                clear_resume_state()
                self._screen = "main"
            self.render_screen(force_new=False)
        elif low in ("yes", "y", "/yes", "✅ yes"):
            with self._lock:
                self._resume_decision = "yes"
                self._pending_yes = True
                if self._screen == "resume":
                    self._screen = "running"
            self.render_screen(force_new=False)
        elif low in ("no", "n", "/no", "❌ no"):
            with self._lock:
                self._resume_decision = "no"
                if self._screen == "resume":
                    self._screen = "main"
            self.render_screen(force_new=False)

    def _poll_loop(self):
        allowed_chat = str((self.tg or {}).get("chat_id", "")).strip()
        token = str((self.tg or {}).get("bot_token", "")).strip()
        if not allowed_chat or not token:
            return
        self._log_remote_event(f"Polling active (chat_id={allowed_chat}, offset={self._offset})")
        consecutive_poll_errs = 0
        while not self._stop_ev.is_set():
            try:
                api_url = f"https://api.telegram.org/bot{token}/getUpdates"
                params = urllib.parse.urlencode({
                    "timeout": 4,
                    "offset": self._offset,
                    "allowed_updates": json.dumps(["message", "edited_message", "callback_query"]),
                }).encode("utf-8")
                req = urllib.request.Request(api_url, data=params, method="POST")
                with _tg_urlopen(req, timeout=8) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                if data.get("ok"):
                    consecutive_poll_errs = 0
                    for upd in data.get("result", []):
                        uid = upd.get("update_id")
                        if isinstance(uid, int) and (uid + 1) > self._offset:
                            self._offset = uid + 1
                            _save_tg_offset(self._offset)
                        cq = upd.get("callback_query")
                        if isinstance(cq, dict):
                            cq_chat = str(((cq.get("message") or {}).get("chat") or {}).get("id", "")).strip()
                            cq_from = str((cq.get("from") or {}).get("id", "")).strip()
                            if allowed_chat in (cq_chat, cq_from):
                                try:
                                    self._handle_callback(cq)
                                except Exception as cb_ex:
                                    self._log_remote_event(f"Callback error: {cb_ex}")
                            else:
                                log_tg_audit(cq_from or cq_chat, "DENIED_CALLBACK", f"chat={cq_chat}")
                                self._log_remote_event(f"Ignored callback from chat={cq_chat} (expected {allowed_chat})")
                            continue
                        msg = upd.get("message") or upd.get("edited_message") or {}
                        if not isinstance(msg, dict) or not msg:
                            continue
                        chat_id = str((msg.get("chat") or {}).get("id", "")).strip()
                        from_id = str((msg.get("from") or {}).get("id", "")).strip()
                        msg_id = msg.get("message_id")
                        doc = msg.get("document")
                        text = msg.get("text") or msg.get("caption") or ""
                        if allowed_chat in (chat_id, from_id):
                            if isinstance(doc, dict):
                                if isinstance(msg_id, int):
                                    threading.Thread(target=delete_telegram_message_safe, args=(token, chat_id, msg_id), daemon=True).start()
                                self._handle_uploaded_proxy_doc(doc)
                            elif text:
                                self._log_remote_event(f"Received text: {text.strip()[:50]}")
                                if isinstance(msg_id, int):
                                    threading.Thread(target=delete_telegram_message_safe, args=(token, chat_id, msg_id), daemon=True).start()
                                try:
                                    self._handle_command_text(text)
                                except Exception as cmd_ex:
                                    self._log_remote_event(f"Text handler error: {cmd_ex}")
                        else:
                            log_tg_audit(from_id or chat_id, "DENIED_MESSAGE", f"chat={chat_id}")
                            self._log_remote_event(f"Ignored msg from chat={chat_id}/from={from_id} (expected {allowed_chat})")
                else:
                    desc = str(data.get("description", "API error"))
                    if "conflict" in desc.lower():
                        self._log_remote_event("⚠️ Telegram Conflict: Another bot instance is running! Close old window.")
                    time.sleep(1.5)
            except Exception as poll_ex:
                consecutive_poll_errs += 1
                if consecutive_poll_errs in (1, 5, 15):
                    self._log_remote_event(f"Polling retry ({consecutive_poll_errs}): {str(poll_ex)[:60]}")
                time.sleep(1.2)
            time.sleep(0.25)


_REMOTE_CTRL = TelegramRemoteController()


def _graceful_shutdown_cleanup(*_args):
    try:
        _REMOTE_CTRL.stop_background(clean_chat=True)
    except Exception:
        pass


atexit.register(_graceful_shutdown_cleanup)
for _sig_name in ("SIGINT", "SIGTERM", "SIGHUP", "SIGBREAK"):
    _sig_obj = getattr(signal, _sig_name, None)
    if _sig_obj is not None:
        try:
            signal.signal(_sig_obj, lambda s, f: (_graceful_shutdown_cleanup(), sys.exit(0)))
        except Exception:
            pass


def delete_telegram_message_safe(bot_token, chat_id, message_id):
    if not bot_token or not chat_id or not message_id:
        return False
    try:
        res = _tg_api_call(bot_token, "deleteMessage", {
            "chat_id": str(chat_id).strip(),
            "message_id": int(message_id),
        })
        return bool(res.get("ok"))
    except Exception:
        return False


def _mask_token(tok):
    if not tok or len(tok) < 12:
        return tok
    return f"{tok[:6]}...{tok[-6:]}"


def configure_telegram_interactive():
    print_section("[ TELEGRAM LIVE DASHBOARD SETUP ]", C.CYAN)
    existing = load_telegram_config() or {}
    saved_tok = existing.get("bot_token", "")
    tok_hint = _mask_token(saved_tok) if saved_tok else ""
    token = ask(C.CYAN, "  1. Bot Token ('clear'=off, '#'=back)", tok_hint, allow_back=True)
    if token == BACK_TOKEN:
        return
    if token == tok_hint and saved_tok:
        token = saved_tok
    if token.lower() in ("clear", "none", "off"):
        if os.path.isfile(TELEGRAM_CONFIG_FILE):
            os.remove(TELEGRAM_CONFIG_FILE)
        print(f"  {C.YELLOW}[DISABLED]{C.RESET}\n")
        return
    chat_id = ask(C.CYAN, "  2. Chat/Channel ID", existing.get("chat_id", ""), allow_back=True)
    if chat_id == BACK_TOKEN:
        return
    cfg = {"bot_token": token.strip(), "chat_id": chat_id.strip()}
    try:
        with open(TELEGRAM_CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
        print(f"  {C.GREEN}[SAVED]{C.RESET} Testing single-message live edit...")
        msg_id = send_telegram_message(cfg["bot_token"], cfg["chat_id"], "⏳ <b>Testing Live Progress Bar...</b>\n<code>[████░░░░░░░░] 30%</code>")
        if isinstance(msg_id, int):
            time.sleep(1.0)
            edit_telegram_message(cfg["bot_token"], cfg["chat_id"], msg_id, "✅ <b>Live Dashboard Connected!</b>\n<code>[████████████] 100%</code>\nSingle-message progress updates are ON.")
            print(f"  {C.GREEN}[OK]{C.RESET} Live edit verified!\n")
        elif msg_id:
            print(f"  {C.GREEN}[OK]{C.RESET} Message delivered!\n")
        else:
            print(f"  {C.RED}[ERROR]{C.RESET} Telegram API rejected credentials.\n")
    except Exception as err:
        print(f"  {C.RED}[ERROR]{C.RESET} {err}\n")


# ==============================================================================
# URLLIB / CURL_CFFI ENGINE (HARDENED TLS + SESSION COOKIES + SMART LINK/CTA)
# ==============================================================================
import http.cookiejar

MAX_HTTP_BODY_BYTES = 1_500_000


def _pick_impersonate_profile(user_agent):
    ua = (user_agent or "").lower()
    if "iphone" in ua or "ipad" in ua:
        return random.choice(["safari17_2_ios", "safari15_5"])
    return random.choice(["chrome124", "chrome120", "chrome116"])


def _build_hardened_ssl_context():
    ctx = ssl.create_default_context()
    try:
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    except Exception:
        pass
    return ctx


def _enrich_browser_headers(base_headers, url="", is_navigation=True):
    """Builds realistic mobile browser HTTP headers matching the User-Agent (iOS vs Android) without clobbering explicit headers."""
    h = dict(base_headers or {})
    ua = h.get("User-Agent", "")
    ua_low = ua.lower()
    is_ios = ("iphone" in ua_low or "ipad" in ua_low)

    if "Accept" not in h:
        if is_ios:
            h["Accept"] = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
        else:
            h["Accept"] = "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8"
    if "Accept-Language" not in h:
        h["Accept-Language"] = "en-US,en;q=0.9"
    if "Accept-Encoding" not in h:
        h["Accept-Encoding"] = "identity"
    if "Upgrade-Insecure-Requests" not in h:
        h["Upgrade-Insecure-Requests"] = "1"
    if "DNT" not in h and random.random() < 0.35:
        h["DNT"] = "1"

    if not is_ios and "chrome/" in ua_low:
        m_ch = re.search(r"Chrome/(\d+)", ua)
        ch_major = m_ch.group(1) if m_ch else "131"
        h.setdefault("Sec-CH-UA", f'"Chromium";v="{ch_major}", "Not_A Brand";v="24"')
        h.setdefault("Sec-CH-UA-Mobile", "?1")
        h.setdefault("Sec-CH-UA-Platform", '"Android"')
        if is_navigation:
            h.setdefault("Sec-Fetch-Dest", "document")
            h.setdefault("Sec-Fetch-Mode", "navigate")
            ref_u = h.get("Referer", "")
            if not ref_u:
                h.setdefault("Sec-Fetch-Site", "none")
            else:
                try:
                    ref_host = urllib.parse.urlsplit(ref_u).netloc.lower()
                    cur_host = urllib.parse.urlsplit(url).netloc.lower()
                    h.setdefault("Sec-Fetch-Site", "same-origin" if (ref_host and ref_host == cur_host) else "cross-site")
                except Exception:
                    h.setdefault("Sec-Fetch-Site", "cross-site")
            h.setdefault("Sec-Fetch-User", "?1")
    return h


def _build_session_opener(proxy_url="", cookie_jar=None):
    handlers = []
    if proxy_url and not proxy_url.startswith("socks5"):
        parsed = urllib.parse.urlsplit(proxy_url)
        clean_proxy = f"{parsed.scheme}://{parsed.hostname}:{parsed.port}" if parsed.port else f"{parsed.scheme}://{parsed.hostname}"
        handlers.append(urllib.request.ProxyHandler({"http": clean_proxy, "https": clean_proxy}))
        proxy_auth = None
        if parsed.username is not None:
            creds = f"{urllib.parse.unquote(parsed.username)}:{urllib.parse.unquote(parsed.password or '')}"
            proxy_auth = "Basic " + base64.b64encode(creds.encode()).decode("ascii")
    else:
        proxy_auth = None

    handlers.append(urllib.request.HTTPSHandler(context=_build_hardened_ssl_context()))
    if cookie_jar is not None:
        handlers.append(urllib.request.HTTPCookieProcessor(cookie_jar))
    return urllib.request.build_opener(*handlers), proxy_auth


def _fetch_via_socks5_with_redirects(url, headers, proxy_url, timeout=15, max_redirects=6, cookie_jar=None):
    """Performs SOCKS5 HTTP/HTTPS GET with cookie persistence and 301/302/303/307/308 redirect following."""
    cur_url = url
    visited_urls = [url]
    last_status, last_reason, last_body = "ERR", "No response", b""

    for _hop in range(max_redirects + 1):
        p = urllib.parse.urlsplit(proxy_url)
        u = urllib.parse.urlsplit(cur_url)
        is_https = u.scheme.lower() == "https"
        t_host = u.hostname
        t_port = u.port or (443 if is_https else 80)
        path = (u.path or "/") + (f"?{u.query}" if u.query else "")
        user = urllib.parse.unquote(p.username) if p.username is not None else None
        pwd = urllib.parse.unquote(p.password or "") if p.username is not None else None

        req_h = _enrich_browser_headers(headers, cur_url)
        if cookie_jar is not None:
            try:
                dummy_req = urllib.request.Request(cur_url, headers=req_h)
                cookie_jar.add_cookie_header(dummy_req)
                if dummy_req.has_header("Cookie"):
                    req_h["Cookie"] = dummy_req.get_header("Cookie")
            except Exception:
                pass

        sock = _socks5_connect(p.hostname, p.port or 1080, t_host, t_port, user, pwd, timeout)
        if is_https:
            sock = _build_hardened_ssl_context().wrap_socket(sock, server_hostname=t_host)
        conn = http.client.HTTPSConnection(t_host, t_port, timeout=timeout) if is_https else http.client.HTTPConnection(t_host, t_port, timeout=timeout)
        conn.sock = sock
        conn.request("GET", path, headers=req_h)
        resp = conn.getresponse()
        raw_body = resp.read(MAX_HTTP_BODY_BYTES)
        resp_headers = resp.getheaders()
        last_status, last_reason, last_body = resp.status, resp.reason, raw_body
        conn.close()

        if cookie_jar is not None:
            try:
                class _HdrShim:
                    def __init__(self, hdrs):
                        self._hdrs = hdrs
                    def get_all(self, name, default=None):
                        vals = [v for k, v in self._hdrs if k.lower() == name.lower()]
                        return vals if vals else default
                class _RespShim:
                    def __init__(self, hdrs):
                        self._h = _HdrShim(hdrs)
                    def info(self):
                        return self._h
                cookie_jar.extract_cookies(_RespShim(resp_headers), urllib.request.Request(cur_url))
            except Exception:
                pass

        if last_status in (301, 302, 303, 307, 308):
            loc = ""
            for k, v in resp_headers:
                if k.lower() == "location":
                    loc = v.strip()
                    break
            if loc:
                nxt = urllib.parse.urljoin(cur_url, loc)
                if nxt not in visited_urls:
                    visited_urls.append(nxt)
                    headers = dict(headers)
                    headers["Referer"] = cur_url
                    cur_url = nxt
                    continue
        break

    return last_status, last_reason, last_body, cur_url


class HttpSessionClient:
    """Stateful HTTP/TLS session keeping cookies, Referer chain, and TLS fingerprint consistent across multi-step visits."""

    def __init__(self, base_headers, proxy_url="", timeout=15):
        self.base_headers = dict(base_headers or {})
        self.proxy_url = proxy_url or ""
        self.timeout = timeout
        self.cookie_jar = http.cookiejar.CookieJar()
        self.impersonate_profile = _pick_impersonate_profile(self.base_headers.get("User-Agent", ""))
        self._cf_session = None
        if CURL_CFFI_AVAILABLE:
            try:
                self._cf_session = curl_requests.Session(impersonate=self.impersonate_profile)
            except Exception:
                self._cf_session = None

    def get(self, url, referer=None, return_body=False, proxy_override=None):
        eff_proxy = self.proxy_url if proxy_override is None else proxy_override
        req_headers = dict(self.base_headers)
        if referer:
            req_headers["Referer"] = referer
        req_headers = _enrich_browser_headers(req_headers, url)

        start = time.perf_counter()
        set_live_status(f"HTTP/TLS -> {short_url(url, 32)}...")

        if self._cf_session is not None:
            try:
                proxies_dict = {"http": eff_proxy, "https": eff_proxy} if eff_proxy else None
                resp = self._cf_session.get(
                    url,
                    headers=req_headers,
                    proxies=proxies_dict,
                    timeout=self.timeout,
                    allow_redirects=True,
                )
                ms = round((time.perf_counter() - start) * 1000, 1)
                reason = getattr(resp, "reason", "OK") or "OK"
                final_u = str(getattr(resp, "url", url) or url)
                if return_body:
                    txt = (resp.text or "")[:MAX_HTTP_BODY_BYTES]
                    return resp.status_code, reason, ms, txt, final_u
                return resp.status_code, reason, ms, final_u
            except Exception:
                pass

        try:
            if eff_proxy.startswith("socks5"):
                st, rsn, raw_b, final_u = _fetch_via_socks5_with_redirects(
                    url, req_headers, eff_proxy, timeout=self.timeout, cookie_jar=self.cookie_jar
                )
                ms = round((time.perf_counter() - start) * 1000, 1)
                if return_body:
                    body_txt = raw_b.decode("utf-8", errors="ignore") if isinstance(raw_b, bytes) else str(raw_b or "")
                    return st, rsn, ms, body_txt, final_u
                return st, rsn, ms, final_u

            opener, proxy_auth = _build_session_opener(eff_proxy, cookie_jar=self.cookie_jar)
            if proxy_auth:
                req_headers["Proxy-Authorization"] = proxy_auth
            req = urllib.request.Request(url, headers=req_headers, method="GET")
            with opener.open(req, timeout=self.timeout) as resp:
                raw_bytes = resp.read(MAX_HTTP_BODY_BYTES)
                final_u = resp.geturl() or url
                ms = round((time.perf_counter() - start) * 1000, 1)
                if return_body:
                    return resp.status, resp.reason, ms, raw_bytes.decode("utf-8", errors="ignore"), final_u
                return resp.status, resp.reason, ms, final_u
        except urllib.error.HTTPError as err:
            ms = round((time.perf_counter() - start) * 1000, 1)
            if return_body:
                return err.code, err.reason, ms, "", url
            return err.code, err.reason, ms, url
        except Exception as err:
            ms = round((time.perf_counter() - start) * 1000, 1)
            if return_body:
                return f"ERR: {err.__class__.__name__}", str(err), ms, "", url
            return f"ERR: {err.__class__.__name__}", str(err), ms, url

    def close(self):
        if self._cf_session is not None:
            try:
                self._cf_session.close()
            except Exception:
                pass


def send_request(url, headers, timeout=15, proxy_url="", return_body=False):
    client = HttpSessionClient(headers, proxy_url=proxy_url, timeout=timeout)
    try:
        res = client.get(url, return_body=return_body)
        if return_body:
            st, rsn, ms, body, _final_u = res
            return st, rsn, ms, body
        st, rsn, ms, _final_u = res
        return st, rsn, ms
    finally:
        client.close()


class _FunnelLinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self._cur_tag = ""
        self._cur_href = ""
        self._cur_is_cta = False
        self._cur_text_parts = []

    def handle_starttag(self, tag, attrs):
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        t = tag.lower()
        if t == "a":
            href = attr_map.get("href", "").strip()
            if href:
                cls_id = (attr_map.get("class", "") + " " + attr_map.get("id", "") + " " + attr_map.get("aria-label", "") + " " + attr_map.get("title", "")).lower()
                is_cta = any(k in cls_id for k in ("cta", "btn", "button", "action", "go", "next", "continue", "call", "offer", "install"))
                self._cur_tag = "a"
                self._cur_href = href
                self._cur_is_cta = is_cta
                self._cur_text_parts = [attr_map.get("aria-label", ""), attr_map.get("title", "")]
        elif t in ("button", "input"):
            onclick_v = attr_map.get("onclick", "") or attr_map.get("data-href", "") or attr_map.get("data-url", "")
            m_oc = re.search(r"""(?:location(?:\.href)?\s*=\s*|window\.open\()\s*['"]([^'"]+)['"]""", onclick_v, re.IGNORECASE)
            if m_oc:
                href_b = m_oc.group(1).strip()
                init_lbl = [attr_map.get("value", ""), attr_map.get("aria-label", ""), attr_map.get("title", "")]
                if t == "input":
                    self.links.append((href_b, True, " ".join(x for x in init_lbl if x).strip()))
                else:
                    self._cur_tag = "button"
                    self._cur_href = href_b
                    self._cur_is_cta = True
                    self._cur_text_parts = init_lbl
        elif t == "meta" and attr_map.get("http-equiv", "").lower() == "refresh":
            content = attr_map.get("content", "")
            m = re.search(r"""url\s*=\s*['"]?([^'"\s>]+)""", content, re.IGNORECASE)
            if m:
                self.links.append((m.group(1).strip(), True, "meta-refresh"))

    def handle_data(self, data):
        if self._cur_href and data:
            self._cur_text_parts.append(data.strip())

    def handle_endtag(self, tag):
        if tag.lower() == self._cur_tag and self._cur_href:
            label_txt = " ".join(p for p in self._cur_text_parts if p).strip()
            self.links.append((self._cur_href, self._cur_is_cta, label_txt))
            self._cur_tag = ""
            self._cur_href = ""
            self._cur_is_cta = False
            self._cur_text_parts = []


def _extract_meta_refresh(html_text, base_url):
    if not html_text:
        return ""
    m = re.search(r"""<meta[^>]+http-equiv=["']?refresh["']?[^>]+content=["']?[^"']*url=([^"'>\s]+)""", html_text, re.IGNORECASE)
    if m:
        return urllib.parse.urljoin(base_url, m.group(1).strip())
    return ""


def _extract_js_redirect(html_text, base_url):
    if not html_text:
        return ""
    patterns = [
        r"""window\.location(?:\.href)?\s*=\s*["']([^"']+)["']""",
        r"""location\.replace\(["']([^"']+)["']\)""",
        r"""location\.assign\(["']([^"']+)["']\)""",
    ]
    for p in patterns:
        m = re.search(p, html_text, re.IGNORECASE)
        if m:
            target = m.group(1).strip()
            if target.startswith(("http://", "https://")):
                return target
            return urllib.parse.urljoin(base_url, target)
    return ""


def _collect_page_candidates(html_text, base_url, visited=None):
    if not html_text:
        return []
    visited_norm = {u.split("#")[0].rstrip("/") for u in (visited or [])}
    base_host = urllib.parse.urlparse(base_url).netloc.lower()
    parser = _FunnelLinkParser()
    try:
        parser.feed(html_text)
    except Exception:
        pass
    bad_exts = (".css", ".js", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".woff", ".woff2", ".webp")
    candidates = []
    for item in parser.links:
        raw_href = item[0]
        is_cta = item[1]
        label_txt = item[2] if len(item) > 2 else ""
        if not raw_href or raw_href.startswith(("#", "javascript:", "mailto:", "tel:", "data:")):
            continue
        abs_url = urllib.parse.urljoin(base_url, raw_href).split("#")[0]
        parsed = urllib.parse.urlparse(abs_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            continue
        if parsed.path.lower().endswith(bad_exts):
            continue
        if abs_url.rstrip("/") in visited_norm:
            continue
        is_ext = parsed.netloc.lower() != base_host
        score = (2 if is_cta else 0) + (1 if is_ext else 0)
        candidates.append((score, abs_url, label_txt))
    return candidates


def _pick_continue_link(html_text, base_url, visited=None):
    candidates = _collect_page_candidates(html_text, base_url, visited=visited)
    if not candidates:
        return ""
    candidates.sort(key=lambda x: -x[0])
    return candidates[0][1]


def _pick_button_or_link_by_text(html_text, base_url, raw_target_text, visited=None):
    """Matches comma-separated button/link text variants in HTML for HTTP/TLS funnel steps."""
    candidates = _collect_page_candidates(html_text, base_url, visited=visited)
    if not candidates:
        return "", ""
    variants = [x.strip().strip("'\"").lower() for x in str(raw_target_text or "").split(",") if x.strip().strip("'\"")]
    if not variants:
        return _pick_continue_link(html_text, base_url, visited=visited), ""

    exact_matches = []
    partial_matches = []
    for score, abs_url, lbl in candidates:
        lbl_low = (lbl or "").lower().strip()
        if not lbl_low:
            continue
        for v in variants:
            if lbl_low == v:
                exact_matches.append((score, abs_url, lbl))
                break
            elif v in lbl_low:
                partial_matches.append((score, abs_url, lbl))
                break

    pool = exact_matches or partial_matches
    if pool:
        chosen = random.choice(pool)
        return chosen[1], chosen[2]
    return "", ""


def urllib_follow_smartlink(url, headers, proxy_url="", max_hops=8, timeout=15):
    start = time.perf_counter()
    chain = [url]
    current = url
    last_status = "ERR"
    err_msg = ""
    client = HttpSessionClient(headers, proxy_url=proxy_url, timeout=timeout)

    try:
        for hop in range(max_hops):
            set_live_status(f"SmartLink Hop {hop + 1}: {short_url(current, 28)}")
            ref_u = chain[-2] if len(chain) >= 2 else headers.get("Referer")
            status, reason, ms, body, landed_u = client.get(current, referer=ref_u, return_body=True)
            last_status = status
            if landed_u and landed_u.rstrip("/") != current.rstrip("/") and landed_u not in chain:
                chain.append(landed_u)
                current = landed_u
            if not isinstance(status, int):
                err_msg = str(reason)[:120]
                break
            if status >= 400:
                break

            target = _extract_meta_refresh(body, current)
            if not target:
                target = _extract_js_redirect(body, current)
            if not target:
                target = _pick_continue_link(body, current, visited=chain)
            if not target or target.rstrip("/") == current.rstrip("/"):
                break
            chain.append(target)
            current = target
            time.sleep(round(random.uniform(0.8, 2.5), 2))
    finally:
        client.close()

    ms_total = round((time.perf_counter() - start) * 1000, 1)
    return {
        "final_url": chain[-1],
        "clicks_done": len(chain) - 1,
        "chain": chain,
        "status": last_status,
        "ms": ms_total,
        "error": err_msg,
    }


# ==============================================================================
# PLAYWRIGHT ENGINE — Security Tiers + WebGL1/2 + Full Screen Sync + Stale Guard
# ==============================================================================
def _to_pw_proxy(proxy_url):
    if not proxy_url:
        return None
    p = urllib.parse.urlsplit(proxy_url)
    if p.scheme not in ("http", "https", "socks5"):
        return None
    cfg = {"server": f"{p.scheme}://{p.hostname}:{p.port or (1080 if p.scheme == 'socks5' else 8080)}"}
    if p.username is not None:
        cfg["username"] = urllib.parse.unquote(p.username)
        cfg["password"] = urllib.parse.unquote(p.password or "")
    return cfg


def _human_delay(min_s=0.4, max_s=1.4):
    time.sleep(round(random.uniform(min_s, max_s), 2))


def _human_mouse_move(page, x, y, steps=None):
    if steps is None:
        steps = random.randint(14, 30)
    try:
        page.mouse.move(x, y, steps=steps)
    except Exception:
        pass


def _human_mouse_wheel_scroll(page, total_delta, steps=None):
    """Simulates gradual multi-tick mouse wheel scrolling instead of an instant jump."""
    if steps is None:
        steps = random.randint(3, 6)
    steps = max(1, steps)
    per_step = total_delta / float(steps)
    for _ in range(steps):
        if page.is_closed():
            break
        jitter = per_step * random.uniform(0.75, 1.25)
        try:
            page.mouse.wheel(0, int(round(jitter)))
        except Exception:
            try:
                page.evaluate(f"window.scrollBy({{top: {int(round(jitter))}, behavior: 'smooth'}})")
            except Exception:
                pass
        time.sleep(round(random.uniform(0.06, 0.16), 2))


def _human_dwell_on_page(page, dwell_min=5.0, dwell_max=12.0, sec_level="medium"):
    """Safe final page dwell: realistic stepped mouse-wheel scrolling & natural pointer movement (zero accidental clicks)."""
    stay_sec = round(random.uniform(dwell_min, dwell_max), 1)
    if stay_sec <= 0:
        return 0.0
    end_ts = time.perf_counter() + stay_sec
    vp = page.viewport_size or {"width": 393, "height": 851}
    w, h = vp["width"], vp["height"]

    # Place cursor naturally inside viewport before wheel events so browsers register real wheel scrolling
    try:
        _human_mouse_move(page, random.randint(int(w * 0.25), int(w * 0.75)), random.randint(int(h * 0.25), int(h * 0.65)), steps=8)
    except Exception:
        pass

    scroll_count = 0
    while time.perf_counter() < end_ts:
        rem = end_ts - time.perf_counter()
        if rem <= 0:
            break
        set_live_status(f"Dwell & scrolling final page ({rem:.0f}s left)...")
        # Bias strongly toward natural downward/upward mouse-wheel scrolling with reading pauses
        if scroll_count == 0:
            action = "scroll_down"
        else:
            action = random.choices(["scroll_down", "scroll_up", "mouse_move", "read_pause"], weights=[45, 25, 18, 12], k=1)[0]

        try:
            if action == "scroll_down":
                _human_mouse_wheel_scroll(page, random.randint(180, 520))
                scroll_count += 1
            elif action == "scroll_up":
                _human_mouse_wheel_scroll(page, -random.randint(110, 320))
                scroll_count += 1
            elif action == "mouse_move":
                tx = random.randint(int(w * 0.15), int(w * 0.85))
                ty = random.randint(int(h * 0.20), int(h * 0.80))
                _human_mouse_move(page, tx, ty)
            elif action == "read_pause":
                pass
        except Exception:
            pass

        rem_after = end_ts - time.perf_counter()
        if rem_after <= 0:
            break
        time.sleep(min(rem_after, round(random.uniform(0.8, 1.9), 2)))
    return stay_sec


def _run_with_watchdog(fn, timeout_sec, fallback_val, *args, **kwargs):
    """Runs `fn` in a daemon thread with a generous wall-clock timeout so slow page loads, dynamic button search, dwell, and browser close do not trigger false timeouts."""
    box = {"done": False, "val": fallback_val, "err": None}

    def _worker():
        try:
            box["val"] = fn(*args, **kwargs)
        except BaseException as exc:
            box["err"] = exc
        finally:
            box["done"] = True

    t = threading.Thread(target=_worker, daemon=True)
    t.start()
    main_timeout = max(5.0, float(timeout_sec))
    t.join(timeout=main_timeout)
    if box["done"]:
        return box["val"]
    # If browser/page is still wrapping up right past timeout, give a grace window to return real results
    t.join(timeout=15.0)
    if box["done"]:
        return box["val"]
    return fallback_val


def _lower_window_behind_on_windows(hwnd_title_hint=""):
    """On Windows, sends matching browser window to bottom Z-order (HWND_BOTTOM) without minimizing or stealing focus."""
    if os.name != "nt":
        return
    try:
        import ctypes
        user32 = ctypes.windll.user32
        HWND_BOTTOM = 1
        SWP_NOMOVE = 0x0002
        SWP_NOSIZE = 0x0001
        SWP_NOACTIVATE = 0x0010

        EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        matched = []

        def _cb(hwnd, _lparam):
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                title_l = (buf.value or "").lower()
                if "chromium" in title_l or "chrome" in title_l:
                    matched.append(hwnd)
            return True

        user32.EnumWindows(EnumWindowsProc(_cb), 0)
        for h in matched[-4:]:
            try:
                user32.SetWindowPos(h, HWND_BOTTOM, -32000, -32000, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
            except Exception:
                pass
    except Exception:
        pass


def _get_offscreen_monitor_coords():
    """Returns coordinates placed past the primary monitor edge (like a secondary/off-screen display)."""
    primary_w = 1920
    try:
        if os.name == "nt":
            import ctypes
            w = int(ctypes.windll.user32.GetSystemMetrics(0))
            if w > 0:
                primary_w = w
    except Exception:
        pass
    return primary_w + 250, 40


def _launch_pw_browser(pw, headless=True):
    """
    Replaces traditional headless mode:
    - Always uses real GUI browser (`headless=False`) so clicks, popups, and navigation work identically.
    - When `headless=True` is chosen, places the browser off-screen past the primary display edge
      (acting like a second monitor position) and lowers it behind active windows.
    """
    want_offscreen = bool(headless)
    is_termux = _is_termux_env()

    base_args = [
        "--disable-blink-features=AutomationControlled",
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--disable-features=IsolateOrigins,site-per-process",
        "--disable-site-isolation-trials",
        "--no-first-run",
        "--no-default-browser-check",
    ]

    if is_termux:
        termux_bin = _find_termux_chromium()
        t_args = list(base_args) + [
            "--disable-setuid-sandbox",
            "--disable-gpu",
            "--disable-software-rasterizer",
            "--no-zygote",
            "--single-process",
        ]
        if termux_bin:
            try:
                return pw.chromium.launch(executable_path=termux_bin, headless=False, args=t_args)
            except Exception:
                safe_t_args = [a for a in t_args if a != "--single-process"]
                return pw.chromium.launch(executable_path=termux_bin, headless=False, args=safe_t_args)
        safe_t_args = [a for a in t_args if a != "--single-process"]
        return pw.chromium.launch(headless=False, args=safe_t_args)

    if want_offscreen:
        ox, oy = _get_offscreen_monitor_coords()
        off_args = list(base_args) + [
            f"--window-position={ox},{oy}",
            "--window-size=420,920",
        ]
        try:
            br = pw.chromium.launch(headless=False, args=off_args)
            threading.Thread(target=lambda: (time.sleep(0.4), _lower_window_behind_on_windows()), daemon=True).start()
            return br
        except Exception:
            pass

    try:
        return pw.chromium.launch(headless=False, args=base_args)
    except Exception:
        minimal_args = ["--disable-blink-features=AutomationControlled", "--no-sandbox", "--disable-dev-shm-usage"]
        return pw.chromium.launch(headless=False, args=minimal_args)


def _apply_stealth_if_needed(page, sec_level="medium"):
    if str(sec_level).lower() == "high":
        fn_st = stealth_sync or _resolve_stealth_callable()
        if callable(fn_st):
            try:
                fn_st(page)
            except Exception:
                pass


def _create_pw_context(browser, headers, geo=None, proxy_url="", is_ios=False, device_profile=None, sec_level="medium"):
    tz_id = (geo or {}).get("timezone") or "America/New_York"
    locale_str = ((geo or {}).get("locale") or "en-US").replace("_", "-")
    sec = str(sec_level or "medium").lower()

    if device_profile:
        is_ios = bool(device_profile.get("is_ios", is_ios))
        is_mobile = bool(device_profile.get("is_mobile", True))
        has_touch = bool(device_profile.get("has_touch", is_mobile))
        vw = int(device_profile.get("viewport_width", 393 if is_ios else 412))
        vh = int(device_profile.get("viewport_height", 709 if is_ios else 783))
        sw = int(device_profile.get("screen_width", vw))
        sh = int(device_profile.get("screen_height", vh + (143 if is_ios else 132)))
        aw = int(device_profile.get("avail_width", sw))
        ah = int(device_profile.get("avail_height", sh - (59 if is_ios else 76)))
        ow = int(device_profile.get("outer_width", vw))
        oh = int(device_profile.get("outer_height", sh))
        dpr = float(device_profile.get("device_scale_factor", 3 if is_ios else 2.625))
        color_depth = int(device_profile.get("color_depth", 24))
        pixel_depth = int(device_profile.get("pixel_depth", 24))
        platform_val = device_profile.get("platform", "iPhone" if is_ios else "Linux armv8l")
        hw_cores = int(device_profile.get("hardware_concurrency", 6 if is_ios else 8))
        dev_mem = int(device_profile.get("device_memory", 6 if is_ios else 8))
        touch_pts = int(device_profile.get("max_touch_points", 5 if is_mobile else 0))
        gl_vendor = device_profile.get("webgl_vendor", "Apple Inc." if is_ios else "Qualcomm")
        gl_renderer = device_profile.get("webgl_renderer", "Apple GPU" if is_ios else "Adreno (TM) 740")
    else:
        is_mobile = True
        has_touch = True
        vw = 393 if is_ios else 412
        vh = 709 if is_ios else 783
        sw = vw
        sh = vh + (143 if is_ios else 132)
        aw = sw
        ah = sh - (59 if is_ios else 76)
        ow = vw
        oh = sh
        dpr = 3 if is_ios else 2.625
        color_depth = 24
        pixel_depth = 24
        platform_val = "iPhone" if is_ios else "Linux armv8l"
        hw_cores = 6 if is_ios else 8
        dev_mem = 6 if is_ios else 8
        touch_pts = 5
        gl_vendor = "Apple Inc." if is_ios else "Qualcomm"
        gl_renderer = "Apple GPU" if is_ios else "Adreno (TM) 740"

    # Enforce logical bounds so screen >= avail >= css viewport
    sw = max(sw, vw)
    sh = max(sh, vh)
    aw = min(max(aw, vw), sw)
    ah = min(max(ah, vh), sh)
    ow = max(ow, vw)
    oh = max(oh, vh)

    viewport = {"width": vw, "height": vh}
    screen_cfg = {"width": sw, "height": sh}

    context = browser.new_context(
        user_agent=headers.get("User-Agent", ""),
        locale=locale_str,
        timezone_id=tz_id,
        ignore_https_errors=True,
        extra_http_headers={
            "Referer": headers.get("Referer", ""),
            "Accept-Language": headers.get("Accept-Language", "en-US,en;q=0.9"),
        },
        viewport=viewport,
        screen=screen_cfg,
        device_scale_factor=dpr,
        is_mobile=is_mobile,
        has_touch=has_touch,
        proxy=_to_pw_proxy(proxy_url),
    )

    if sec == "light":
        return context

    fp_payload = json.dumps({
        "platform": platform_val,
        "hardwareConcurrency": hw_cores,
        "deviceMemory": dev_mem,
        "maxTouchPoints": touch_pts,
        "webglVendor": gl_vendor,
        "webglRenderer": gl_renderer,
        "screenWidth": sw,
        "screenHeight": sh,
        "availWidth": aw,
        "availHeight": ah,
        "outerWidth": ow,
        "outerHeight": oh,
        "colorDepth": color_depth,
        "pixelDepth": pixel_depth,
        "dpr": dpr,
        "fullSync": (sec == "high"),
    })

    context.add_init_script(f"""
        (() => {{
            const FP = {fp_payload};
            const defineProp = (obj, prop, val) => {{
                try {{
                    Object.defineProperty(obj, prop, {{ get: () => val, configurable: true }});
                }} catch (e) {{}}
            }};
            defineProp(Navigator.prototype, 'platform', FP.platform);
            defineProp(Navigator.prototype, 'hardwareConcurrency', FP.hardwareConcurrency);
            defineProp(Navigator.prototype, 'deviceMemory', FP.deviceMemory);
            defineProp(Navigator.prototype, 'maxTouchPoints', FP.maxTouchPoints);
            defineProp(Navigator.prototype, 'webdriver', undefined);

            if (window.screen) {{
                defineProp(window.screen, 'width', FP.screenWidth);
                defineProp(window.screen, 'height', FP.screenHeight);
                defineProp(window.screen, 'availWidth', FP.availWidth);
                defineProp(window.screen, 'availHeight', FP.availHeight);
                defineProp(window.screen, 'colorDepth', FP.colorDepth);
                defineProp(window.screen, 'pixelDepth', FP.pixelDepth);
            }}
            defineProp(window, 'outerWidth', FP.outerWidth);
            defineProp(window, 'outerHeight', FP.outerHeight);
            defineProp(window, 'devicePixelRatio', FP.dpr);

            if (FP.fullSync) {{
                const hookWebGL = (Proto) => {{
                    if (!Proto || !Proto.prototype || !Proto.prototype.getParameter) return;
                    const origGetParam = Proto.prototype.getParameter;
                    Proto.prototype.getParameter = function(param) {{
                        if (param === 37445) return FP.webglVendor;
                        if (param === 37446) return FP.webglRenderer;
                        return origGetParam.apply(this, arguments);
                    }};
                }};
                hookWebGL(window.WebGLRenderingContext);
                hookWebGL(window.WebGL2RenderingContext);
            }}

            const sanitizeSdp = (sdp) => {{
                if (!sdp || typeof sdp !== 'string') return sdp;
                return sdp.split('\\r\\n').filter(line => !line.startsWith('a=candidate:')).join('\\r\\n');
            }};
            const wrapPeerConnection = (OrigPC) => {{
                if (!OrigPC) return OrigPC;
                const WrappedPC = function(config, constraints) {{
                    const safeConfig = Object.assign({{}}, config || {{}}, {{ iceServers: [] }});
                    const pc = new OrigPC(safeConfig, constraints);
                    const origCreateOffer = pc.createOffer.bind(pc);
                    pc.createOffer = function(opts) {{
                        return origCreateOffer(opts).then(offer => {{
                            if (offer && offer.sdp) offer.sdp = sanitizeSdp(offer.sdp);
                            return offer;
                        }});
                    }};
                    const origCreateAnswer = pc.createAnswer.bind(pc);
                    pc.createAnswer = function(opts) {{
                        return origCreateAnswer(opts).then(ans => {{
                            if (ans && ans.sdp) ans.sdp = sanitizeSdp(ans.sdp);
                            return ans;
                        }});
                    }};
                    pc.addIceCandidate = () => Promise.resolve();
                    return pc;
                }};
                WrappedPC.prototype = OrigPC.prototype;
                return WrappedPC;
            }};
            if (window.RTCPeerConnection) {{
                window.RTCPeerConnection = wrapPeerConnection(window.RTCPeerConnection);
            }}
            if (window.webkitRTCPeerConnection) {{
                window.webkitRTCPeerConnection = wrapPeerConnection(window.webkitRTCPeerConnection);
            }}
            if (!FP.fullSync || FP.platform.indexOf('Linux') !== -1) {{
                if (!window.chrome) {{
                    window.chrome = {{ runtime: {{}}, app: {{ isInstalled: false }} }};
                }}
            }}
            defineProp(Navigator.prototype, 'languages', Object.freeze(['en-US', 'en']));
            if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {{
                navigator.mediaDevices.getUserMedia = () => Promise.reject(new DOMException('Permission denied', 'NotAllowedError'));
            }}
        }})();
    """)
    return context


def _split_button_texts(raw_target):
    """Splits comma-separated button texts (e.g. 'Call Now, Message') into clean unique labels."""
    parts = [x.strip().strip("'\"") for x in str(raw_target or "").split(",") if x.strip().strip("'\"")]
    unique = []
    seen = set()
    for p in parts:
        k = p.lower()
        if k not in seen:
            seen.add(k)
            unique.append(p)
    return unique if unique else [str(raw_target or "").strip().strip("'\"")]


def _find_and_interact_element(context, page, target_text, human_click=True, sec_level="medium"):
    text_variants = _split_button_texts(target_text)
    clean_txt = text_variants[0]

    # Build fast selectors per text variant (prioritize clickable buttons/links first, then any matching text)
    selector_pairs = []
    for txt in text_variants:
        esc_css = txt.replace('"', '\\"')
        escaped = re.escape(txt)
        selector_pairs.extend([
            (txt, f'button:has-text("{esc_css}"), a:has-text("{esc_css}"), [role="button"]:has-text("{esc_css}")'),
            (txt, f"text=/^{escaped}$/i"),
            (txt, f"text=/{escaped}/i"),
        ])

    # Poll & scroll progressively (up to ~6.5s) to discover lazy-loaded, animated, or below-the-fold buttons across all variants
    for _attempt in range(8):
        visible_matches = []
        seen_coords = set()

        all_pages = list(reversed(context.pages))
        for p in all_pages:
            if p.is_closed():
                continue
            try:
                frames = [p.main_frame] + [f for f in p.frames if f != p.main_frame]
            except Exception:
                continue
            for frame in frames:
                for matched_label, sel in selector_pairs:
                    try:
                        loc = frame.locator(sel)
                        cnt = min(loc.count(), 25)
                        for idx in range(cnt):
                            el = loc.nth(idx)
                            box = None
                            try:
                                box = el.bounding_box(timeout=250)
                            except Exception:
                                box = None
                            if not box or box["width"] < 4 or box["height"] < 4:
                                # Headless fallback check for fixed/transformed elements
                                try:
                                    rect = el.evaluate("""node => {
                                        const st = window.getComputedStyle(node);
                                        if (!st || st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity || '1') === 0) return null;
                                        const r = node.getBoundingClientRect();
                                        return (r && r.width >= 4 && r.height >= 4) ? {x: r.x, y: r.y, width: r.width, height: r.height} : null;
                                    }""")
                                    if rect:
                                        box = rect
                                except Exception:
                                    pass
                            if not box or box["width"] < 4 or box["height"] < 4:
                                continue
                            coord_key = (id(p), round(box["x"], 1), round(box["y"], 1))
                            if coord_key in seen_coords:
                                continue
                            seen_coords.add(coord_key)
                            visible_matches.append((p, frame, sel, idx, el, matched_label))
                    except Exception:
                        continue
            if visible_matches:
                break

        if visible_matches:
            break
        if _attempt < 7:
            active_p = all_pages[0] if all_pages else page
            try:
                if _attempt >= 1:
                    scroll_dir = random.randint(240, 480) if _attempt < 5 else -random.randint(350, 700)
                    _human_mouse_wheel_scroll(active_p, scroll_dir, steps=3)
            except Exception:
                pass
            time.sleep(0.75)

    if not visible_matches:
        return False, page, "", ""

    total_found = len(visible_matches)
    chosen_idx = random.randrange(total_found)
    p, frame, sel, idx, el, clean_txt = visible_matches[chosen_idx]

    try:
        if not el.is_visible(timeout=500):
            fresh_loc = frame.locator(sel)
            fresh_cnt = fresh_loc.count()
            if fresh_cnt > 0:
                el = fresh_loc.nth(min(idx, fresh_cnt - 1))
    except Exception:
        pass

    try:
        el.scroll_into_view_if_needed(timeout=1500)
    except Exception:
        pass

    box = None
    try:
        box = el.bounding_box()
    except Exception:
        box = None

    href_val = ""
    try:
        href_val = el.evaluate("""node => {
            const a = node.tagName === 'A' ? node : node.closest('a');
            if (!a) return '';
            const h = a.getAttribute('href') || '';
            if (!h || h.startsWith('#') || h.startsWith('javascript:')) return '';
            return a.href || '';
        }""")
    except Exception:
        href_val = ""

    tx = (box["x"] + box["width"] * random.uniform(0.3, 0.7)) if box else None
    ty = (box["y"] + box["height"] * random.uniform(0.3, 0.7)) if box else None

    if human_click and tx is not None and ty is not None:
        _human_mouse_move(p, tx, ty)
        _human_delay(0.10, 0.25)

    pages_before = len(context.pages)
    url_before = ""
    try:
        url_before = p.url or ""
    except Exception:
        url_before = ""

    popup_page = None
    try:
        with context.expect_page(timeout=2200) as popup_info:
            try:
                el.click(timeout=3500, force=True)
            except Exception:
                try:
                    el.evaluate("node => { if (typeof node.focus === 'function') node.focus(); node.click(); }")
                except Exception:
                    pass
            if tx is not None and ty is not None:
                try:
                    p.mouse.click(tx, ty)
                except Exception:
                    pass
        popup_page = popup_info.value
    except Exception:
        # No popup opened within 2.2s — ensure click / mouse event still ran cleanly
        if tx is not None and ty is not None:
            try:
                p.mouse.click(tx, ty)
            except Exception:
                pass
        try:
            el.evaluate("node => { if (typeof node.focus === 'function') node.focus(); node.click(); }")
        except Exception:
            pass

    # Wait for URL change or navigation after click
    nav_deadline = time.perf_counter() + 2.5
    while time.perf_counter() < nav_deadline:
        if len(context.pages) > pages_before:
            break
        try:
            if (p.url or "") != url_before:
                break
        except Exception:
            pass
        time.sleep(0.15)

    url_after = ""
    try:
        url_after = p.url or ""
    except Exception:
        url_after = ""

    if len(context.pages) == pages_before and url_after == url_before and href_val.startswith(("http://", "https://")):
        try:
            p.goto(href_val, wait_until="domcontentloaded", timeout=25000)
        except Exception:
            pass
    match_tag = f" [match {chosen_idx + 1}/{total_found}]" if total_found > 1 else ""

    if len(context.pages) > pages_before:
        newest = context.pages[-1]
        _apply_stealth_if_needed(newest, sec_level)
        try:
            newest.wait_for_load_state("domcontentloaded", timeout=10000)
        except Exception:
            pass
        dest = newest.url or href_val or f"Clicked [{clean_txt}]"
        lbl_tag = f" '{clean_txt}'" if len(text_variants) > 1 else ""
        return True, newest, dest, f"Popup Tab{lbl_tag}{match_tag}"

    try:
        p.wait_for_load_state("domcontentloaded", timeout=5000)
    except Exception:
        pass

    if href_val.startswith(("http://", "https://")) and p.url == frame.url and href_val != p.url:
        try:
            p.goto(href_val, wait_until="domcontentloaded", timeout=20000)
        except Exception:
            pass

    lbl_tag = f" '{clean_txt}'" if len(text_variants) > 1 else ""
    mode_note = (f"Link Followed{lbl_tag}{match_tag}" if href_val else f"Popup Triggered{lbl_tag}{match_tag}")
    dest = p.url or href_val or f"Clicked [{clean_txt}]"
    return True, p, dest, mode_note


def playwright_visit_url(url, headers, geo=None, proxy_url="", dwell_min=5.0, dwell_max=12.0,
                         headless=True, is_ios=False, device_profile=None, sec_level="medium"):
    if not PLAYWRIGHT_AVAILABLE:
        return "ERR: PW missing", "Playwright not installed", 0.0, ""

    start = time.perf_counter()
    try:
        with sync_playwright() as pw:
            set_live_status("Launching browser...")
            browser = _launch_pw_browser(pw, headless=headless)
            context = _create_pw_context(browser, headers, geo=geo, proxy_url=proxy_url, is_ios=is_ios, device_profile=device_profile, sec_level=sec_level)
            page = context.new_page()
            _apply_stealth_if_needed(page, sec_level)

            set_live_status(f"Opening {short_url(url, 30)}...")
            resp = page.goto(url, wait_until="domcontentloaded", timeout=35000)
            status = resp.status if resp else 200
            reason = resp.status_text if resp else "OK"

            if str(sec_level).lower() != "light":
                try:
                    page.wait_for_load_state("networkidle", timeout=7000)
                except PWTimeout:
                    pass

            _human_dwell_on_page(page, dwell_min=dwell_min, dwell_max=dwell_max, sec_level=sec_level)

            final_url = page.url or url
            context.close()
            browser.close()
            ms = round((time.perf_counter() - start) * 1000, 1)
            return status, reason, ms, final_url
    except Exception as e:
        ms = round((time.perf_counter() - start) * 1000, 1)
        return f"ERR: {e.__class__.__name__}", str(e)[:120], ms, url


def playwright_run_multistep_funnel(steps_list, headers, geo=None, proxy_url="", gap_min=2.0, gap_max=5.0,
                                    dwell_min=5.0, dwell_max=12.0, headless=True, is_ios=False,
                                    device_profile=None, sec_level="medium"):
    if not PLAYWRIGHT_AVAILABLE:
        return False, [(1, steps_list[0], "ERR", 0.0, False, "Playwright missing")]

    results = []
    session_ok = True
    visited = set()
    sec = str(sec_level or "medium").lower()

    try:
        with sync_playwright() as pw:
            set_live_status("Launching browser...")
            browser = _launch_pw_browser(pw, headless=headless)
            context = _create_pw_context(browser, headers, geo=geo, proxy_url=proxy_url, is_ios=is_ios, device_profile=device_profile, sec_level=sec)
            page = context.new_page()
            _apply_stealth_if_needed(page, sec)

            total_steps = len(steps_list)
            for s_idx, spec in enumerate(steps_list, 1):
                st_start = time.perf_counter()
                spec_clean = str(spec or "").strip()

                if spec_clean.lower().startswith("click:"):
                    btn_text = spec_clean.split(":", 1)[1].strip()
                    set_live_status(f"Step {s_idx}/{total_steps}: Searching & scrolling for '{btn_text}'...")
                    clicked, active_page, landed_url, action_note = _find_and_interact_element(
                        context, page, btn_text, human_click=(sec != "light"), sec_level=sec
                    )
                    page = active_page
                    ms = round((time.perf_counter() - st_start) * 1000, 1)
                    if clicked:
                        disp = f"[{btn_text}] ({action_note}) -> {landed_url}"
                        results.append((s_idx, disp, 200, ms, True, ""))
                    else:
                        # Smart Fallback: If Step 1 already loaded and target text isn't found after scrolling,
                        # treat current page as final dwell page, scroll naturally for dwell_min..dwell_max, and exit cleanly!
                        if s_idx > 1 and results:
                            cur_u = page.url or ""
                            disp = f"[{btn_text}] (Text not found -> Dwell Mode) -> {cur_u}"
                            results.append((s_idx, disp, 200, ms, True, ""))
                            session_ok = True
                            break
                        err_txt_s = f"Button '{btn_text}' not found"
                        _REMOTE_CTRL.update_runtime_snapshot(last_error_bn=_explain_error_simple(err_txt_s))
                        session_ok = False
                        results.append((s_idx, f"[{btn_text}]", "ERR: Text not found", ms, False, err_txt_s))
                        break

                elif spec_clean.lower() == "auto":
                    set_live_status(f"Step {s_idx}/{total_steps}: Finding auto link...")
                    cur_html = page.content() if not page.is_closed() else ""
                    next_u = _pick_continue_link(cur_html, page.url, visited=visited)
                    if not next_u:
                        ms = round((time.perf_counter() - st_start) * 1000, 1)
                        if s_idx > 1 and results:
                            cur_u = page.url or ""
                            results.append((s_idx, f"auto (No link -> Dwell Mode) -> {cur_u}", 200, ms, True, ""))
                            session_ok = True
                            break
                        session_ok = False
                        results.append((s_idx, "auto", "ERR: No link", ms, False, "No auto link found"))
                        break
                    visited.add(next_u.split("#")[0].rstrip("/"))
                    resp = page.goto(next_u, wait_until="domcontentloaded", timeout=30000)
                    st_code = resp.status if resp else 200
                    ms = round((time.perf_counter() - st_start) * 1000, 1)
                    s_ok = isinstance(st_code, int) and 200 <= st_code < 400
                    results.append((s_idx, page.url or next_u, st_code, ms, s_ok, ""))
                    if not s_ok:
                        session_ok = False
                        break

                else:
                    target_u = spec_clean if spec_clean.startswith(("http://", "https://")) else "https://" + spec_clean
                    set_live_status(f"Step {s_idx}/{total_steps}: Opening {short_url(target_u, 26)}...")
                    visited.add(target_u.split("#")[0].rstrip("/"))
                    resp = page.goto(target_u, wait_until="domcontentloaded", timeout=35000)
                    st_code = resp.status if resp else 200
                    try:
                        page.wait_for_load_state("load", timeout=5000)
                    except PWTimeout:
                        pass
                    if sec != "light":
                        try:
                            page.wait_for_load_state("networkidle", timeout=5000)
                        except PWTimeout:
                            pass
                    time.sleep(0.6)
                    ms = round((time.perf_counter() - st_start) * 1000, 1)
                    s_ok = isinstance(st_code, int) and 200 <= st_code < 400
                    results.append((s_idx, page.url or target_u, st_code, ms, s_ok, ""))
                    if not s_ok:
                        session_ok = False
                        break

                if s_idx < total_steps:
                    sgap = round(random.uniform(gap_min, gap_max), 1)
                    if sec == "light":
                        sgap = min(sgap, 1.5)
                    if sgap > 0:
                        set_live_status(f"Waiting {sgap}s before Step {s_idx + 1}...")
                        time.sleep(sgap)

            if session_ok:
                eff_dw_min = dwell_min if dwell_max > 0 else 3.0
                eff_dw_max = dwell_max if dwell_max > 0 else 6.0
                dwell_start = time.perf_counter()
                try:
                    active_final = context.pages[-1] if context.pages else page
                    active_final.wait_for_load_state("domcontentloaded", timeout=8000)
                    _human_dwell_on_page(active_final, dwell_min=eff_dw_min, dwell_max=eff_dw_max, sec_level=sec)
                    dwell_elapsed = round((time.perf_counter() - dwell_start) * 1000, 1)
                    if results:
                        last_idx, last_disp, last_st, last_ms, last_ok, last_err = results[-1]
                        results[-1] = (last_idx, f"{last_disp} [Dwell {round(dwell_elapsed/1000, 1)}s]", last_st, round(last_ms + dwell_elapsed, 1), last_ok, last_err)
                except Exception:
                    pass

            set_live_status("Closing browser...")
            try:
                context.close()
            except Exception:
                pass
            try:
                browser.close()
            except Exception:
                pass
    except Exception as e:
        session_ok = False
        err_short = str(e).splitlines()[0][:80] if str(e) else e.__class__.__name__
        results.append((len(results) + 1, "Browser", f"ERR: {e.__class__.__name__}: {err_short}", 0.0, False, str(e)[:120]))

    return session_ok, results


def playwright_follow_smartlink(url, headers, geo=None, proxy_url="", max_clicks=12, max_wait_sec=45,
                                dwell_min=5.0, dwell_max=12.0, headless=True,
                                smart_domains=None, human_click=True, is_ios=False,
                                device_profile=None, sec_level="medium"):
    if not PLAYWRIGHT_AVAILABLE:
        return {
            "final_url": url, "clicks_done": 0, "chain": [url],
            "status": "ERR", "ms": 0.0,
            "error": "Playwright not installed",
        }

    smart_domains = smart_domains or SMARTLINK_DOMAINS
    start = time.perf_counter()
    chain = [url]
    clicks_done = 0
    last_status = "ERR"
    err_msg = ""
    sec = str(sec_level or "medium").lower()

    try:
        with sync_playwright() as pw:
            set_live_status("Launching browser...")
            browser = _launch_pw_browser(pw, headless=headless)
            context = _create_pw_context(browser, headers, geo=geo, proxy_url=proxy_url, is_ios=is_ios, device_profile=device_profile, sec_level=sec)
            page = context.new_page()
            _apply_stealth_if_needed(page, sec)
            page.set_default_timeout(max_wait_sec * 1000)

            set_live_status(f"Opening {short_url(url, 28)}...")
            try:
                resp = page.goto(url, wait_until="domcontentloaded", timeout=max_wait_sec * 1000)
                last_status = resp.status if resp else 200
                if sec != "light":
                    try:
                        page.wait_for_load_state("networkidle", timeout=10000)
                    except PWTimeout:
                        pass
            except PWTimeout:
                err_msg = "Initial load timeout"
            except Exception as e:
                err_msg = str(e)[:120]

            if page.url and page.url not in chain:
                chain.append(page.url)

            _human_delay(0.5 if sec == "light" else 0.8, 1.0 if sec == "light" else 1.8)

            selectors = [
                "text=/continue|skip|proceed|next|verify|i'm not a robot|click here|watch|download|get link|open|tap to install/i",
                "button:visible",
                "[role='button']:visible",
                "input[type='submit']:visible",
                "a.btn:visible, a.button:visible, a[class*='cta']:visible",
            ]

            for _round in range(max_clicks):
                if clicks_done >= max_clicks:
                    break
                set_live_status(f"SmartLink step {clicks_done + 1}...")
                clicked_this_round = 0

                for sel in selectors:
                    if clicks_done >= max_clicks:
                        break
                    try:
                        loc = page.locator(sel)
                        n = min(loc.count(), 4)
                        for idx in range(n):
                            if clicks_done >= max_clicks:
                                break
                            try:
                                el = loc.nth(idx)
                                if not el.is_visible(timeout=600) or not el.is_enabled(timeout=600):
                                    continue
                                box = el.bounding_box()
                                if not box or box["width"] < 5 or box["height"] < 5:
                                    continue
                                if human_click and sec != "light":
                                    tx = box["x"] + box["width"] * random.uniform(0.3, 0.7)
                                    ty = box["y"] + box["height"] * random.uniform(0.3, 0.7)
                                    _human_mouse_move(page, tx, ty)
                                    _human_delay(0.1, 0.25)

                                el.click(timeout=3000)
                                clicks_done += 1
                                clicked_this_round += 1
                                try:
                                    page.wait_for_load_state("domcontentloaded", timeout=6000)
                                except PWTimeout:
                                    pass
                                if page.url and page.url not in chain:
                                    chain.append(page.url)
                                _human_delay(0.5 if sec == "light" else 0.8, 1.0 if sec == "light" else 1.6)
                                break
                            except Exception:
                                continue
                        if clicked_this_round > 0:
                            break
                    except Exception:
                        continue

                try:
                    pages = context.pages
                    if len(pages) > 1:
                        for extra in pages[1:]:
                            try:
                                _apply_stealth_if_needed(extra, sec)
                                extra.wait_for_load_state("domcontentloaded", timeout=5000)
                                if extra.url and extra.url not in chain:
                                    chain.append(extra.url)
                                page = extra
                            except Exception:
                                pass
                except Exception:
                    pass

                if clicked_this_round == 0:
                    break

            if dwell_max > 0:
                _human_dwell_on_page(page, dwell_min=dwell_min, dwell_max=dwell_max, sec_level=sec)

            final_url = page.url
            if final_url and final_url not in chain:
                chain.append(final_url)

            set_live_status("Closing browser...")
            try:
                context.close()
            except Exception:
                pass
            try:
                browser.close()
            except Exception:
                pass
    except Exception as e:
        err_msg = str(e)[:150]

    ms = round((time.perf_counter() - start) * 1000, 1)
    return {
        "final_url": chain[-1],
        "clicks_done": clicks_done,
        "chain": chain,
        "status": last_status if isinstance(last_status, int) else "ERR",
        "ms": ms,
        "error": err_msg,
    }


def _is_smartlink_host(host, smart_domains=None):
    smart_domains = smart_domains or SMARTLINK_DOMAINS
    host = (host or "").lower()
    for d in smart_domains:
        if host == d or host.endswith("." + d):
            return True
    return False


# ==============================================================================
# SETUP FLOWS (HARDENED & PREFILL-SAFE)
# ==============================================================================
def _build_wizard_proxy_step_ui(wiz, data, active_proxy_spec=""):
    w_val = data.get("workers", 1)
    is_profile_flow = bool(data.get("save_as_profile")) or (data.get("edit_idx") is not None)
    saved_files = scan_termux_txt_files()
    kb_rows = []
    seen_vals = set()

    cur_pf_px = str((data.get("prefill") or {}).get("raw_proxy") or "").strip()
    if cur_pf_px and cur_pf_px.lower() != "none":
        seen_vals.add(cur_pf_px)
        kb_rows.append([{"text": f"📌 Current: {cur_pf_px[:28]}", "callback_data": f"wiz:val:{cur_pf_px}"}])

    for item in saved_files[:6]:
        rel_p = os.path.relpath(item["path"], BASE_DIR).replace("\\", "/")
        if rel_p in seen_vals:
            continue
        seen_vals.add(rel_p)
        kb_rows.append([{"text": f"📄 Saved: {rel_p[:30]}", "callback_data": f"wiz:val:{rel_p}"}])

    if active_proxy_spec and active_proxy_spec.lower() != "none" and active_proxy_spec not in seen_vals:
        seen_vals.add(active_proxy_spec)
        kb_rows.append([{"text": f"🔌 Active: {active_proxy_spec[:28]}", "callback_data": f"wiz:val:{active_proxy_spec}"}])

    kb_rows.append([{"text": "🚫 Direct (No Proxy)", "callback_data": "wiz:val:none"}])

    if is_profile_flow:
        mode_note = (
            "📂 <b>Profile Mode:</b> Any pasted proxies or uploaded <code>.txt</code> will be "
            "<b>saved permanently</b> to your <code>proxies/</code> folder and attached to this profile."
        )
    else:
        mode_note = (
            "⚡ <b>Instant Run Mode:</b> Select a saved proxy file below, tap <b>Direct (No Proxy)</b>, "
            "or paste new proxy line(s) right here (you will be asked whether to save permanently or use temporarily)."
        )

    prompt_txt = (
        f"🌐 <b>Proxy Setup</b> (Workers: {w_val})\n\n"
        f"{mode_note}\n\n"
        "• Tap a saved proxy file or <b>Direct (No Proxy)</b> below\n"
        "• Or paste proxy string(s) / upload a <code>.txt</code> file in chat:"
    )
    default_next = cur_pf_px or (active_proxy_spec if active_proxy_spec and active_proxy_spec != "none" else "none")
    return prompt_txt, {"inline_keyboard": kb_rows}, default_next


def _save_temp_pasted_proxies(raw_text):
    """Writes pasted proxy lines to a temporary runtime file without polluting permanent proxies/ folder."""
    txt = str(raw_text or "").strip()
    if not txt:
        return "", 0
    raw_tokens = []
    for line in txt.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if "," in s and not s.startswith(("http://", "https://", "socks5://", "socks5h://")):
            for part in s.split(","):
                if part.strip():
                    raw_tokens.append(part.strip())
        else:
            raw_tokens.append(s)
    valid_parsed = []
    seen = set()
    for tok in raw_tokens:
        if not _looks_like_proxy_line(tok):
            continue
        p_url = smart_parse_proxy(tok)
        if p_url and p_url not in seen:
            seen.add(p_url)
            valid_parsed.append(p_url)
    if not valid_parsed:
        return "", 0
    tmp_dir = os.path.join(BASE_DIR, "tmp_proxies")
    os.makedirs(tmp_dir, exist_ok=True)
    tmp_fp = os.path.join(tmp_dir, f"temp_run_{int(time.time())}_{random.randint(100,999)}.txt")
    with open(tmp_fp, "w", encoding="utf-8") as f:
        f.write("\n".join(valid_parsed) + "\n")
    return os.path.relpath(tmp_fp, BASE_DIR).replace("\\", "/"), len(valid_parsed)


def _classify_step_input(raw_val):
    s = str(raw_val or "").strip()
    if not s:
        return ""
    low = s.lower()
    if low in ("auto", "skip", "none", "off"):
        return low
    if low.startswith("click:"):
        return s
    if "," in s:
        return f"click:{s}"
    if low.startswith(("http://", "https://")):
        return s
    if " " not in s and "." in s and not s.endswith("."):
        parts = s.split(".")
        if len(parts[-1]) >= 2 and parts[-1].isalpha():
            return "https://" + s
    return f"click:{s}"


def _prompt_flexible_proxy_cli(current_default="none", is_profile=False):
    saved_files = scan_termux_txt_files()
    print(f"\n  {C.CYAN}{C.BOLD}[ PROXY SETUP ]{C.RESET}")
    if saved_files:
        print(f"  {C.WHITE}Saved Proxy Files:{C.RESET}")
        for idx, item in enumerate(saved_files[:8], 1):
            rel_p = os.path.relpath(item["path"], BASE_DIR).replace("\\", "/")
            print(f"    {C.GREEN}[{idx}]{C.RESET} {rel_p}")
    print(f"  {C.DIM}Enter file #, path, 'none' for Direct, or paste proxy string(s) directly:{C.RESET}")
    ans = ask(C.MAGENTA, "  Proxy choice", current_default, allow_back=True)
    if ans == BACK_TOKEN:
        return BACK_TOKEN
    s = ans.strip()
    if not s or s.lower() == "none":
        return "none"
    if s.isdigit() and 1 <= int(s) <= min(8, len(saved_files)):
        return os.path.relpath(saved_files[int(s) - 1]["path"], BASE_DIR).replace("\\", "/")
    clean_chk = s.split("@", 1)[0].strip() if "@" in s else s
    if os.path.isfile(clean_chk) or os.path.isfile(os.path.join(BASE_DIR, clean_chk)):
        return s
    if _looks_like_proxy_line(s):
        if is_profile:
            save_perm = True
        else:
            perm_ans = ask(C.YELLOW, "  Save these proxies permanently to proxies/ folder? (y/n)", "n", allow_back=False)
            save_perm = perm_ans.strip().lower() in ("y", "yes", "1")
        if save_perm:
            saved_rel, _, tot_n, _ = extract_and_save_pasted_proxies(s)
            if saved_rel and tot_n > 0:
                custom_nm = ask(C.CYAN, "  Custom file name (Enter=default)", os.path.basename(saved_rel), allow_back=False)
                if custom_nm and custom_nm != os.path.basename(saved_rel):
                    saved_rel = rename_proxy_file_safe(saved_rel, custom_nm)
                print(f"  {C.GREEN}[SAVED]{C.RESET} {saved_rel} ({tot_n} proxies)")
                return saved_rel
        else:
            tmp_rel, tmp_cnt = _save_temp_pasted_proxies(s)
            if tmp_rel and tmp_cnt > 0:
                print(f"  {C.CYAN}[TEMP]{C.RESET} Using {tmp_cnt} temporary proxy(s) for this run only.")
                return tmp_rel
    return s


def setup_run_config(force_smart_burst=False, force_schedule=False, preset_pacer=None,
                     engine="urllib", pw_headless=True, sec_level="medium", workers=1, traffic_source="auto", prefill=None):
    mode_lbl = "SCHEDULE" if force_schedule else ("SMART BURST" if force_smart_burst else "DIRECT")
    print(f"\n{C.MAGENTA}{C.BOLD}[ SETUP — {mode_lbl} ]{C.RESET} {_engine_badge(engine, pw_headless, sec_level)} {C.DIM}('#' = Back){C.RESET}\n")

    pf = prefill or {}
    urls = list(pf.get("urls") or [])
    total = _safe_int(pf.get("total", DEFAULT_CLICKS), DEFAULT_CLICKS, min_v=1)
    raw_delay = str(pf.get("raw_delay", DEFAULT_DELAY))
    final_dwell = str(pf.get("final_dwell", DEFAULT_FINAL_DWELL if engine == "playwright" else "0"))
    raw_proxy = str(pf.get("raw_proxy") or find_default_proxy_file())
    raw_ref = str(pf.get("raw_ref", "auto"))
    pacer = preset_pacer
    step = 0

    while step <= 7:
        if step == 0:
            raw_urls = ask(C.CYAN, "  1. Target URL(s)", ",".join(urls) if urls else "", allow_back=True)
            if raw_urls == BACK_TOKEN:
                return BACK_TOKEN
            parsed_urls = [u if u.startswith(("http://", "https://")) else "https://" + u
                           for u in (x.strip() for x in raw_urls.split(",")) if u]
            if not parsed_urls:
                print(f"  {C.RED}[ERROR]{C.RESET} Enter at least one valid URL.\n")
                continue
            urls = parsed_urls
            step = 1
        elif step == 1:
            ans = ask(C.GREEN, "  2. Total clicks", total, allow_back=True)
            if ans == BACK_TOKEN:
                step = 0; continue
            total = _safe_int(ans, DEFAULT_CLICKS, min_v=1)
            step = 2
        elif step == 2:
            if force_smart_burst or force_schedule:
                raw_delay = "schedule" if force_schedule else "burst"
                step = 3; continue
            ans = ask(C.YELLOW, "  3. Delay between clicks ('20', '30m', 'burst', '0')", raw_delay, allow_back=True)
            if ans == BACK_TOKEN:
                step = 1; continue
            raw_delay = ans
            step = 3
        elif step == 3:
            if engine == "playwright":
                ans = ask(C.CYAN, "  4. Final Link Visit/Dwell Time (sec, e.g. '5-12')", final_dwell, allow_back=True)
                if ans == BACK_TOKEN:
                    step = 2 if not (force_smart_burst or force_schedule) else 1; continue
                final_dwell = ans.strip() or DEFAULT_FINAL_DWELL
            step = 4
        elif step == 4:
            ans = _prompt_flexible_proxy_cli(raw_proxy, is_profile=bool(prefill is not None))
            if ans == BACK_TOKEN:
                step = 3 if engine == "playwright" else (2 if not (force_smart_burst or force_schedule) else 1); continue
            raw_proxy = ans
            step = 5
        elif step == 5:
            ans = ask(C.YELLOW, "  6. Custom Referer URL(s)", raw_ref, allow_back=True)
            if ans == BACK_TOKEN:
                step = 4; continue
            raw_ref = ans
            step = 6
        elif step == 6:
            if preset_pacer is not None:
                preset_pacer.effective_total = max(1, int(total))
                pacer = preset_pacer
            elif force_schedule or raw_delay.strip().lower() == "schedule":
                pacer = configure_timezone_schedule(total)
                if pacer == BACK_TOKEN:
                    step = 5; continue
            elif force_smart_burst or raw_delay.strip().lower() == "burst":
                pacer = configure_smart_burst(total)
                if pacer == BACK_TOKEN:
                    step = 5; continue
            else:
                pacer = None
            step = 7
        elif step == 7:
            confirm = ask(C.GREEN, "  Press Enter to CONTINUE", "", allow_back=True)
            if confirm == BACK_TOKEN:
                step = 6 if (force_smart_burst or raw_delay.strip().lower() in ("burst", "schedule")) and preset_pacer is None else 5
                continue
            step = 8

    return {
        "urls": urls,
        "total": pacer.effective_total if pacer else total,
        "raw_delay": raw_delay,
        "final_dwell": final_dwell,
        "raw_proxy": raw_proxy,
        "raw_ref": raw_ref,
        "pacer": pacer.to_dict() if pacer else None,
        "engine": engine,
        "pw_headless": pw_headless,
        "security_level": sec_level,
        "workers": workers,
        "traffic_source": _normalize_source_choice(traffic_source),
        "smart_link_mode": False,
        "funnel_urls": None,
    }


def setup_funnel_config(engine="urllib", pw_headless=True, sec_level="medium", workers=1, traffic_source="auto", prefill=None):
    print(f"\n{C.CYAN}{C.BOLD}[ SETUP — MULTI-STEP CUSTOM FUNNEL ]{C.RESET} {_engine_badge(engine, pw_headless, sec_level)} {C.DIM}('#' = Back){C.RESET}")
    print(f"  {C.DIM}Tip: Step 1 = Landing URL. Step 2+ = 1 or multiple Button Texts separated by comma (e.g. FREE, Call Now, Download) or URL.{C.RESET}\n")

    pf = prefill or {}
    existing_steps = pf.get("funnel_urls") if isinstance(pf.get("funnel_urls"), list) and len(pf.get("funnel_urls")) >= 2 else None
    num_steps = len(existing_steps) if existing_steps else 3
    step_values = [s.replace("click:", "", 1) if s.lower().startswith("click:") else s for s in existing_steps] if existing_steps else ["", "FREE", "Tap to Install"]

    total = _safe_int(pf.get("total", DEFAULT_CLICKS), DEFAULT_CLICKS, min_v=1)
    funnel_gap = str(pf.get("funnel_gap", "2-5"))
    final_dwell = str(pf.get("final_dwell", DEFAULT_FINAL_DWELL))
    raw_delay = str(pf.get("raw_delay", DEFAULT_DELAY))
    raw_proxy = str(pf.get("raw_proxy") or find_default_proxy_file())
    raw_ref = str(pf.get("raw_ref", "auto"))
    pacer = None

    while True:
        ans = ask(C.CYAN, "  0. How many steps in this funnel? (2, 3, 4...)", num_steps, allow_back=True)
        if ans == BACK_TOKEN:
            return BACK_TOKEN
        parsed_n = _safe_int(ans, 0, min_v=0)
        if 2 <= parsed_n <= 10:
            num_steps = parsed_n
            break
        print(f"  {C.RED}[ERROR]{C.RESET} Enter a number between 2 and 10.\n")

    if len(step_values) < num_steps:
        while len(step_values) < num_steps:
            step_values.append("auto")
    elif len(step_values) > num_steps:
        step_values = step_values[:num_steps]

    total_substeps = num_steps + 7
    cur = 0
    while cur < total_substeps:
        if cur < num_steps:
            if cur == 0:
                ans = ask(C.CYAN, "  1. Step 1 — Landing Page URL", step_values[0], allow_back=True)
                if ans == BACK_TOKEN:
                    return BACK_TOKEN
                u = ans.strip()
                if not u:
                    print(f"  {C.RED}[ERROR]{C.RESET} Enter a valid Landing URL.\n"); continue
                step_values[0] = u if u.startswith(("http://", "https://")) else "https://" + u
                cur += 1
            else:
                default_hint = step_values[cur] if step_values[cur] else "auto"
                ans = ask(C.CYAN, f"  {cur + 1}. Step {cur + 1} — Button Text(s) (comma-separated) or URL", default_hint, allow_back=True)
                if ans == BACK_TOKEN:
                    cur -= 1; continue
                classified = _classify_step_input(ans)
                if not classified:
                    print(f"  {C.RED}[ERROR]{C.RESET} Enter button text (e.g. FREE) or URL.\n"); continue
                step_values[cur] = classified
                cur += 1

        elif cur == num_steps:
            ans = ask(C.GREEN, f"  {cur + 1}. Total Funnel Sessions", total, allow_back=True)
            if ans == BACK_TOKEN:
                cur -= 1; continue
            total = _safe_int(ans, DEFAULT_CLICKS, min_v=1)
            cur += 1

        elif cur == num_steps + 1:
            ans = ask(C.YELLOW, f"  {cur + 1}. Step-to-Step Gap (sec)", funnel_gap, allow_back=True)
            if ans == BACK_TOKEN:
                cur -= 1; continue
            funnel_gap = ans.strip() or "2-5"
            cur += 1

        elif cur == num_steps + 2:
            ans = ask(C.CYAN, f"  {cur + 1}. Final Link Visit/Dwell Time (sec)", final_dwell, allow_back=True)
            if ans == BACK_TOKEN:
                cur -= 1; continue
            final_dwell = ans.strip() or DEFAULT_FINAL_DWELL
            cur += 1

        elif cur == num_steps + 3:
            ans = ask(C.YELLOW, f"  {cur + 1}. Session Delay ('20','30m','burst','schedule','0')", raw_delay, allow_back=True)
            if ans == BACK_TOKEN:
                cur -= 1; continue
            raw_delay = ans
            cur += 1

        elif cur == num_steps + 4:
            ans = _prompt_flexible_proxy_cli(raw_proxy, is_profile=bool(prefill is not None))
            if ans == BACK_TOKEN:
                cur -= 1; continue
            raw_proxy = ans
            cur += 1

        elif cur == num_steps + 5:
            ans = ask(C.YELLOW, f"  {cur + 1}. Initial Referer URL(s)", raw_ref, allow_back=True)
            if ans == BACK_TOKEN:
                cur -= 1; continue
            raw_ref = ans
            cur += 1

        elif cur == num_steps + 6:
            dl = raw_delay.strip().lower()
            if dl == "schedule":
                pacer = configure_timezone_schedule(total)
                if pacer == BACK_TOKEN:
                    cur -= 1; continue
            elif dl == "burst":
                pacer = configure_smart_burst(total)
                if pacer == BACK_TOKEN:
                    cur -= 1; continue
            else:
                pacer = None

            confirm = ask(C.GREEN, f"  Press Enter to CONTINUE {num_steps}-Step Funnel", "", allow_back=True)
            if confirm == BACK_TOKEN:
                cur -= 1; continue
            break

    final_steps = [step_values[0]] + [
        (_classify_step_input(s) if not str(s).startswith(("http://", "https://", "click:", "auto", "skip")) else s)
        for s in step_values[1:]
    ]

    return {
        "urls": [final_steps[0]],
        "funnel_urls": final_steps,
        "funnel_gap": funnel_gap,
        "final_dwell": final_dwell,
        "total": pacer.effective_total if pacer else total,
        "raw_delay": raw_delay,
        "raw_proxy": raw_proxy,
        "raw_ref": raw_ref,
        "pacer": pacer.to_dict() if pacer else None,
        "engine": engine,
        "pw_headless": pw_headless,
        "security_level": sec_level,
        "workers": workers,
        "traffic_source": _normalize_source_choice(traffic_source),
        "smart_link_mode": False,
    }


def setup_smart_mode_config(engine="urllib", pw_headless=True, sec_level="medium", workers=1, traffic_source="auto", prefill=None):
    print(f"\n{C.MAGENTA}{C.BOLD}[ SETUP — SMART MODE (BURST + SCHEDULE) ]{C.RESET} {_engine_badge(engine, pw_headless, sec_level)} {C.DIM}('#' = Back){C.RESET}\n")
    pf = prefill or {}
    pacer_type = (pf.get("pacer") or {}).get("type", "burst")
    default_sub = "2" if pacer_type == "schedule" else "1"

    print(f"  {C.CYAN}{C.BOLD}[1]{C.RESET} Smart Burst Mode   {C.DIM}(Wave bursts + intra-gap + cooldown breaks){C.RESET}")
    print(f"  {C.YELLOW}{C.BOLD}[2]{C.RESET} Schedule Mode (TZ) {C.DIM}(Day/Night timezone-aware pacing){C.RESET}\n")

    sub = ask(C.MAGENTA, "  Select Smart Pacing Style", default_sub, allow_back=True)
    if sub == BACK_TOKEN:
        return BACK_TOKEN
    if sub.strip() == "2":
        return setup_run_config(
            force_schedule=True,
            engine=engine,
            pw_headless=pw_headless,
            sec_level=sec_level,
            workers=workers,
            traffic_source=traffic_source,
            prefill=pf,
        )
    return setup_run_config(
        force_smart_burst=True,
        engine=engine,
        pw_headless=pw_headless,
        sec_level=sec_level,
        workers=workers,
        traffic_source=traffic_source,
        prefill=pf,
    )


def setup_smartlink_config(engine="playwright", pw_headless=True, sec_level="medium", workers=1, traffic_source="auto", prefill=None):
    print(f"\n{C.RED}{C.BOLD}[ SETUP — SMART LINK MODE ]{C.RESET} {_engine_badge(engine, pw_headless, sec_level)} {C.DIM}('#' = Back){C.RESET}\n")
    pf = prefill or {}
    url = (pf.get("urls") or [""])[0]
    total = _safe_int(pf.get("total", DEFAULT_CLICKS), DEFAULT_CLICKS, min_v=1)
    raw_delay = str(pf.get("raw_delay", DEFAULT_DELAY))
    final_dwell = str(pf.get("final_dwell", DEFAULT_FINAL_DWELL))
    raw_proxy = str(pf.get("raw_proxy") or find_default_proxy_file())
    raw_ref = str(pf.get("raw_ref", "auto"))
    max_clicks = str(pf.get("max_clicks", "12"))
    pacer = None
    step = 0

    while step <= 7:
        if step == 0:
            ans = ask(C.CYAN, "  1. Smart Link URL", url, allow_back=True)
            if ans == BACK_TOKEN:
                return BACK_TOKEN
            u = ans.strip()
            if not u:
                print(f"  {C.RED}[ERROR]{C.RESET} Enter a valid URL.\n"); continue
            url = u if u.startswith(("http://", "https://")) else "https://" + u
            step = 1
        elif step == 1:
            ans = ask(C.GREEN, "  2. Total clicks", total, allow_back=True)
            if ans == BACK_TOKEN:
                step = 0; continue
            total = _safe_int(ans, DEFAULT_CLICKS, min_v=1)
            step = 2
        elif step == 2:
            ans = ask(C.YELLOW, "  3. Delay ('20','30m','burst','0')", raw_delay, allow_back=True)
            if ans == BACK_TOKEN:
                step = 1; continue
            raw_delay = ans; step = 3
        elif step == 3:
            if engine == "playwright":
                ans = ask(C.CYAN, "  4. Final Link Visit/Dwell Time (sec)", final_dwell, allow_back=True)
                if ans == BACK_TOKEN:
                    step = 2; continue
                final_dwell = ans.strip() or DEFAULT_FINAL_DWELL
            step = 4
        elif step == 4:
            ans = ask(C.MAGENTA, "  5. Proxy IP or .txt file", raw_proxy, allow_back=True)
            if ans == BACK_TOKEN:
                step = 3 if engine == "playwright" else 2; continue
            raw_proxy = ans; step = 5
        elif step == 5:
            ans = ask(C.YELLOW, "  6. Referer URL(s)", raw_ref, allow_back=True)
            if ans == BACK_TOKEN:
                step = 4; continue
            raw_ref = ans; step = 6
        elif step == 6:
            if engine == "playwright":
                ans = ask(C.CYAN, "  7. Max clicks per page", max_clicks, allow_back=True)
                if ans == BACK_TOKEN:
                    step = 5; continue
                max_clicks = ans
            step = 7
        elif step == 7:
            dl = raw_delay.strip().lower()
            if dl == "schedule":
                pacer = configure_timezone_schedule(total)
                if pacer == BACK_TOKEN:
                    step = 6; continue
            elif dl == "burst":
                pacer = configure_smart_burst(total)
                if pacer == BACK_TOKEN:
                    step = 6; continue
            else:
                pacer = None
            confirm = ask(C.GREEN, "  Press Enter to CONTINUE Smart Link", "", allow_back=True)
            if confirm == BACK_TOKEN:
                step = 6; continue
            break

    return {
        "urls": [url],
        "funnel_urls": None,
        "total": pacer.effective_total if pacer else total,
        "raw_delay": raw_delay,
        "final_dwell": final_dwell,
        "raw_proxy": raw_proxy,
        "raw_ref": raw_ref,
        "pacer": pacer.to_dict() if pacer else None,
        "engine": engine,
        "pw_headless": pw_headless,
        "security_level": sec_level,
        "workers": workers,
        "traffic_source": _normalize_source_choice(traffic_source),
        "smart_link_mode": True,
        "max_clicks": _safe_int(max_clicks, 12, min_v=1, max_v=50),
    }


# ==============================================================================
# SUMMARY & SELF-HEALING ERROR PROMPT
# ==============================================================================
def _handle_consecutive_errors_prompt(engine, consecutive_errors):
    _REMOTE_CTRL.set_error_recovery_active(engine, consecutive_errors)
    with _UI_LOCK:
        print(f"\n  {C.RED}{C.BOLD}[WARNING] {consecutive_errors} consecutive errors detected.{C.RESET}")
        print(f"  {C.WHITE}Choose recovery action (or tap button in Telegram):{C.RESET}")
        print(f"    {C.GREEN}[1]{C.RESET} Continue retrying")
        if engine == "playwright":
            print(f"    {C.CYAN}[2]{C.RESET} Switch to Fast HTTP (urllib/TLS) mode")
        print(f"    {C.YELLOW}[3]{C.RESET} Pause & save progress")
        sys.stdout.write(f"{C.YELLOW}  Action{C.RESET} {C.DIM}[Enter=1]{C.RESET}: ")
        sys.stdout.flush()

    while True:
        tg_ch = _REMOTE_CTRL.consume_error_recovery_choice()
        if tg_ch:
            with _UI_LOCK:
                print(f"{tg_ch} [via Telegram]")
            return tg_ch
        if os.name == "nt":
            import msvcrt
            if msvcrt.kbhit():
                ch = msvcrt.getwch()
                with _UI_LOCK:
                    print(ch)
                if ch == "2" and engine == "playwright":
                    _REMOTE_CTRL.ensure_control_panel()
                    return "switch_urllib"
                if ch == "3":
                    _REMOTE_CTRL.ensure_control_panel()
                    return "stop"
                _REMOTE_CTRL.ensure_control_panel()
                return "continue"
        else:
            r, _, _ = select.select([sys.stdin], [], [], 0.15)
            if r:
                ans = sys.stdin.readline().strip()
                if ans == "2" and engine == "playwright":
                    _REMOTE_CTRL.ensure_control_panel()
                    return "switch_urllib"
                if ans == "3":
                    _REMOTE_CTRL.ensure_control_panel()
                    return "stop"
                _REMOTE_CTRL.ensure_control_panel()
                return "continue"
        time.sleep(0.1)


def print_summary(ok_count, fail_count, app_hits, url_hits, log_rows, elapsed_sec=0.0):
    log_file = ""
    times = []
    ios_count = 0
    android_count = 0
    countries = {}
    statuses = {}
    if log_rows:
        log_file = os.path.join(BASE_DIR, f"click_log_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.csv")
        try:
            all_keys = []
            for r in log_rows:
                for k in r.keys():
                    if k not in all_keys:
                        all_keys.append(k)
            with open(log_file, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=all_keys)
                writer.writeheader()
                writer.writerows(log_rows)
        except Exception:
            pass
        for r in log_rows:
            if isinstance(r.get("time_ms"), (int, float)):
                times.append(float(r["time_ms"]))
            dev = str(r.get("device", ""))
            if dev.startswith("iOS"):
                ios_count += 1
            elif dev.startswith("Android"):
                android_count += 1
            cc = str(r.get("country", "Unknown"))
            countries[cc] = countries.get(cc, 0) + 1
            st = str(r.get("status", "Unknown"))
            statuses[st] = statuses.get(st, 0) + 1

    total_done = ok_count + fail_count
    rate = round((ok_count * 100.0 / total_done), 1) if total_done else 0.0
    avg_ms = round(sum(times) / len(times), 1) if times else 0.0
    min_ms = round(min(times), 1) if times else 0.0
    max_ms = round(max(times), 1) if times else 0.0
    dur_str = _fmt_time(elapsed_sec).strip() if elapsed_sec > 0 else "0.0s"

    print_section("[ SUMMARY REPORT ]", C.YELLOW)
    lines = [
        f"  {C.GREEN}{C.BOLD}[OK]: {ok_count}{C.RESET} | {C.RED}{C.BOLD}[ERR]: {fail_count}{C.RESET} | {C.CYAN}Rate: {rate}%{C.RESET}",
        f"  {C.WHITE}Duration :{C.RESET} {C.YELLOW}{dur_str}{C.RESET}  |  {C.WHITE}Total:{C.RESET} {total_done}",
        f"  {C.WHITE}Latency  :{C.RESET} avg {C.CYAN}{avg_ms}ms{C.RESET} {C.DIM}({min_ms}-{max_ms}ms){C.RESET}",
        f"  {C.WHITE}Devices  :{C.RESET} {C.CYAN}iOS {ios_count}{C.RESET} | {C.GREEN}Android {android_count}{C.RESET}",
    ]
    if statuses:
        st_str = ", ".join(f"{k}:{v}" for k, v in sorted(statuses.items(), key=lambda x: -x[1])[:4])
        lines.append(f"  {C.WHITE}Statuses :{C.RESET} {C.DIM}{short_url(st_str, term_width() - 14)}{C.RESET}")
    if countries:
        cc_str = ", ".join(f"{k}:{v}" for k, v in sorted(countries.items(), key=lambda x: -x[1])[:6])
        lines.append(f"  {C.WHITE}Countries:{C.RESET} {GEO_COLOR}{short_url(cc_str, term_width() - 14)}{C.RESET}")
    lines.append(f"\n  {C.MAGENTA}{C.BOLD}Traffic Sources :{C.RESET}")
    for k, v in sorted(app_hits.items(), key=lambda x: -x[1]):
        pct = round((v * 100.0 / total_done), 1) if total_done else 0.0
        pad = " " * max(0, 10 - len(k))
        lines.append(f"    • {format_app(k)}{pad} : {C.WHITE}{C.BOLD}{v}{C.RESET} {C.DIM}({pct}%){C.RESET}")
    lines.append(f"\n  {C.CYAN}{C.BOLD}Hits Per Target :{C.RESET}")
    url_len = max(20, term_width() - 14)
    for u, c in url_hits.items():
        lines.append(f"    • {C.DIM}{short_url(u, url_len)}{C.RESET} ({C.WHITE}{C.BOLD}{c}{C.RESET})")
    if log_file:
        lines.append(f"\n  {C.GREEN}{C.BOLD}CSV Log :{C.RESET} {C.YELLOW}{short_url(os.path.basename(log_file), term_width() - 13)}{C.RESET}")
    reveal_lines(lines, delay=0.025)
    print(f"{C.YELLOW}{C.BOLD}" + "=" * term_width() + f"{C.RESET}")
    desk_count = max(0, len(log_rows) - ios_count - android_count) if log_rows else 0
    return {
        "ok_count": ok_count,
        "fail_count": fail_count,
        "total_done": total_done,
        "rate": rate,
        "duration_str": dur_str,
        "avg_ms": avg_ms,
        "min_ms": min_ms,
        "max_ms": max_ms,
        "ios_count": ios_count,
        "android_count": android_count,
        "desktop_count": desk_count,
        "statuses": statuses,
        "countries": countries,
        "app_hits": dict(app_hits),
        "url_hits": dict(url_hits),
        "csv_path": log_file,
        "csv_filename": os.path.basename(log_file) if log_file else "",
    }


# ==============================================================================
# EXECUTION ENGINE (THREAD-SAFE PARALLEL & SINGLE-LINE CLEAN LIVE STATUS)
# ==============================================================================
def execute_run(versions, cfg, resume_state=None):
    cfg = _normalize_profile_cfg(cfg)
    save_last_config(cfg)
    urls = cfg["urls"]
    funnel_urls = cfg.get("funnel_urls")
    is_funnel = bool(funnel_urls and len(funnel_urls) >= 2)
    is_smart = bool(cfg.get("smart_link_mode"))
    engine = cfg.get("engine", "urllib")
    pw_headless = bool(cfg.get("pw_headless", True))
    sec_level = cfg.get("security_level", "medium")
    workers = _safe_int(cfg.get("workers", 1), 1, min_v=1, max_v=2)
    traffic_source = _normalize_source_choice(cfg.get("traffic_source", "auto"))

    if engine == "playwright" and not check_playwright_or_warn():
        print(f"  {C.YELLOW}[FALLBACK]{C.RESET} Switching to Fast HTTP (urllib) mode.")
        engine = "urllib"
        cfg["engine"] = "urllib"

    f_min, f_max = parse_delay(cfg.get("funnel_gap", "2-5")) if is_funnel else (0.0, 0.0)
    dw_min, dw_max = parse_delay(cfg.get("final_dwell", DEFAULT_FINAL_DWELL))
    total = int(cfg["total"])
    pacer = pacer_from_dict(cfg.get("pacer"))
    if pacer:
        total = pacer.effective_total
        min_d, max_d = 0.0, 0.0
        delay_txt = f"TZ {pacer.tz_name}" if isinstance(pacer, TimezoneSchedulePacer) else f"Burst {pacer.burst_min}-{pacer.burst_max}"
    else:
        min_d, max_d = parse_delay(cfg.get("raw_delay", DEFAULT_DELAY))
        delay_txt = f"{min_d}s" if min_d == max_d else f"{min_d}s-{max_d}s"

    proxies = load_proxies(cfg.get("raw_proxy", "none"))
    custom_referers = parse_referers(cfg.get("raw_ref", "auto"))
    proxy_txt = f"Gateway ({mask_proxy(proxies[0])})" if len(proxies) == 1 else (f"{len(proxies)} Proxies" if proxies else "Direct")
    mode_name = "SMARTLINK" if is_smart else (f"{len(funnel_urls)}-STEP FUNNEL" if is_funnel else "DIRECT")
    engine_label = f"Playwright ({'Headless' if pw_headless else 'Visible'} | {sec_level.upper()})" if engine == "playwright" else ("HTTP + TLS/JA3" if CURL_CFFI_AVAILABLE else "Fast HTTP (urllib)")

    start_idx = 1
    ok_count = 0
    fail_count = 0
    url_hits = {u: 0 for u in (funnel_urls if is_funnel else urls) if u not in ("auto", "skip") and not u.startswith("click:")}
    app_hits = {}
    log_rows = []

    if resume_state:
        start_idx = _safe_int(resume_state.get("done", 0), 0, min_v=0) + 1
        ok_count = _safe_int(resume_state.get("ok_count", 0), 0, min_v=0)
        fail_count = _safe_int(resume_state.get("fail_count", 0), 0, min_v=0)
        if isinstance(resume_state.get("url_hits"), dict):
            url_hits = resume_state["url_hits"]
        if isinstance(resume_state.get("app_hits"), dict):
            app_hits = resume_state["app_hits"]

    title = f"{mode_name} ({start_idx - 1}/{total} -> {total}) | {delay_txt}"
    print_section(title, C.GREEN)
    print(f"  {C.WHITE}Engine  :{C.RESET} {_engine_badge(engine, pw_headless, sec_level)} {C.DIM}({engine_label}){C.RESET}")
    src_disp = format_source_choice(traffic_source)
    print(f"  {C.WHITE}Browser :{C.RESET} {C.GREEN}{src_disp}{C.RESET}")
    if workers > 1:
        print(f"  {C.WHITE}Workers :{C.RESET} {C.CYAN}{workers} parallel tasks{C.RESET}")
    if engine == "playwright" and dw_max > 0:
        print(f"  {C.WHITE}Dwell   :{C.RESET} {C.CYAN}{dw_min}s-{dw_max}s{C.RESET} {C.DIM}(Final link visit){C.RESET}")
    print(f"  {C.WHITE}Proxy   :{C.RESET} {C.MAGENTA}{proxy_txt}{C.RESET}")
    print(f"  {C.DIM}Type 'q' + Enter anytime to pause & save.{C.RESET}\n")

    log_info(f"Session started: mode={mode_name} engine={engine} total={total} workers={workers} proxy={proxy_txt}")
    tg_live = TelegramLiveTracker(mode_name, engine_label, proxy_txt, total)
    tg_live.start(start_done=start_idx - 1, ok_count=ok_count, fail_count=fail_count)

    if os.name == "nt":
        try:
            import msvcrt
            while msvcrt.kbhit():
                msvcrt.getwch()
        except Exception:
            pass

    _REMOTE_CTRL.clear_force_stop()
    run_stop_ev = threading.Event()
    app_schedule = build_app_schedule(total, forced_source=traffic_source)
    _REMOTE_CTRL.update_runtime_snapshot(
        active=True, mode=mode_name, engine=engine_label,
        pw_headless=pw_headless, security_level=sec_level,
        traffic_source=traffic_source, done=start_idx - 1,
        total=total, ok=ok_count, fail=fail_count,
        status_text=f"Running {mode_name}",
    )
    _REMOTE_CTRL.ensure_control_panel()
    consecutive_errors = 0
    completed_cleanly = False
    start_ts = time.perf_counter()

    def _run_single_task(i, forced_app, w_tag=""):
        nonlocal ok_count, fail_count, consecutive_errors, engine

        if _check_user_stop(run_stop_ev):
            return False, ""

        proxy_url = random.choice(proxies) if proxies else ""

        prefix = f"[{w_tag} #{i}/{total}]" if w_tag else f"[{i}/{total}]"
        set_live_status(f"{prefix} Checking IP & Location...")
        geo = _run_with_watchdog(
            detect_ip_geo, 16.0,
            _build_geo_dict(mask_proxy(proxy_url) if proxy_url else "Direct", extract_country_from_proxy(proxy_url) or "US"),
            proxy_url,
        )
        device, app, ua, device_profile = build_geo_user_agent(geo, versions, forced_app=forced_app)
        is_ios = device.startswith("iOS")
        init_ref = random.choice(custom_referers) if custom_referers else APP_REFERERS.get(app, "https://www.google.com/")
        headers = {"User-Agent": ua, "Accept-Language": geo["accept_lang"], "Referer": init_ref}

        status = "ERR"
        ms = 0.0
        is_ok = False
        last_hit_summary = ""
        url_len = max(24, term_width() - 14)

        if is_smart:
            if engine == "playwright":
                smart_timeout = 160.0 + float(dw_max)
                res = _run_with_watchdog(
                    playwright_follow_smartlink,
                    smart_timeout,
                    {"final_url": urls[0], "clicks_done": 0, "chain": [urls[0]], "status": "ERR: WatchdogTimeout", "ms": round(smart_timeout * 1000, 1), "error": "Session watchdog timeout"},
                    urls[0], headers,
                    geo=geo, proxy_url=proxy_url,
                    max_clicks=int(cfg.get("max_clicks", 12)),
                    max_wait_sec=45,
                    dwell_min=dw_min, dwell_max=dw_max,
                    headless=pw_headless,
                    smart_domains=SMARTLINK_DOMAINS,
                    human_click=(sec_level != "light"),
                    is_ios=is_ios,
                    device_profile=device_profile,
                    sec_level=sec_level,
                )
            else:
                res = urllib_follow_smartlink(
                    urls[0], headers,
                    proxy_url=proxy_url,
                    max_hops=8, timeout=15,
                )
            status = res["status"]
            ms = res["ms"]
            final_url = res["final_url"]
            chain = res["chain"]
            clicks_n = res["clicks_done"]
            final_host = urllib.parse.urlparse(final_url).netloc.lower()
            if isinstance(status, int) and 200 <= status < 400 and (clicks_n > 0 or not _is_smartlink_host(final_host)):
                is_ok = True

            with _STATS_LOCK:
                url_hits[final_url] = url_hits.get(final_url, 0) + 1
                app_hits[app] = app_hits.get(app, 0) + 1
                ok_count += 1 if is_ok else 0
                fail_count += 0 if is_ok else 1
                cur_ok, cur_err = ok_count, fail_count
                log_rows.append({
                    "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "click_no": i, "result": "SUCCESS" if is_ok else "ERROR",
                    "engine": engine, "security": sec_level, "device": device, "app": app,
                    "country": geo["country"], "locale": geo["locale"],
                    "timezone": geo["timezone"], "exit_ip": geo["ip"],
                    "url": final_url, "referer": init_ref,
                    "status": status, "time_ms": ms, "user_agent": ua,
                    "hops": " | ".join(chain), "clicks_done": clicks_n,
                })

            last_hit_summary = f"{geo['country']} | {app} -> {short_url(final_url, 30)}"
            badge = f"{C.GREEN}{C.BOLD}[OK]{C.RESET}" if is_ok else f"{C.RED}{C.BOLD}[ERR]{C.RESET}"
            s_color = C.GREEN if is_ok else C.RED
            dev_color = C.CYAN if is_ios else C.GREEN
            card = [
                f"{C.WHITE}{C.BOLD}[#{i}/{total}]{C.RESET} {_engine_badge(engine, pw_headless, sec_level)} {badge} {s_color}{clicks_n} clicks{C.RESET} {C.DIM}({ms}ms){C.RESET}",
                f"{C.DIM}Stats  :{C.RESET} {C.GREEN}OK:{cur_ok}{C.RESET} | {C.RED}ERR:{cur_err}{C.RESET}",
                f"{C.DIM}Device :{C.RESET} {dev_color}{device}{C.RESET} | {format_app(app)}",
                f"{C.DIM}Geo/IP :{C.RESET} {GEO_COLOR}{geo['ip']} ({geo['country']} | {geo['locale']}){C.RESET}",
                f"{C.DIM}Referer:{C.RESET} {C.YELLOW}{short_url(init_ref, url_len)}{C.RESET}",
                f"{C.DIM}Final  :{C.RESET} {C.CYAN}{short_url(final_url, url_len)}{C.RESET}",
            ]
            if res.get("error"):
                card.append(f"{C.RED}Issue  : {short_url(res['error'], url_len)}{C.RESET}")
            render_session_card(card, shaded=(i % 2 == 0))

        elif is_funnel:
            active = [u for u in funnel_urls if u and u != "skip"]
            total_steps = len(active)
            step_results = []

            if engine == "playwright":
                funnel_timeout = 120.0 + (len(active) * (40.0 + float(f_max))) + float(dw_max)
                session_ok, step_results = _run_with_watchdog(
                    playwright_run_multistep_funnel,
                    funnel_timeout,
                    (False, [(1, active[0], "ERR: WatchdogTimeout", round(funnel_timeout * 1000, 1), False, "Browser session timed out & auto-recovered")]),
                    active, headers,
                    geo=geo, proxy_url=proxy_url,
                    gap_min=f_min, gap_max=f_max,
                    dwell_min=dw_min, dwell_max=dw_max,
                    headless=pw_headless, is_ios=is_ios,
                    device_profile=device_profile,
                    sec_level=sec_level,
                )
                with _STATS_LOCK:
                    for s_idx, f_url, st, sms, s_ok, s_err in step_results:
                        url_hits[f_url] = url_hits.get(f_url, 0) + 1
                        log_rows.append({
                            "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                            "click_no": f"{i}-S{s_idx}",
                            "result": "SUCCESS" if s_ok else "ERROR",
                            "engine": engine, "security": sec_level, "device": device, "app": app,
                            "country": geo["country"], "locale": geo["locale"],
                            "timezone": geo["timezone"], "exit_ip": geo["ip"],
                            "url": f_url, "referer": init_ref,
                            "status": st, "time_ms": sms, "user_agent": ua,
                        })
            else:
                cur_ref = init_ref
                session_ok = True
                visited = set()
                last_body = ""
                last_final = active[0]
                http_client = HttpSessionClient(headers, proxy_url=proxy_url, timeout=16)

                try:
                    for s_idx, f_spec in enumerate(active, 1):
                        set_live_status(f"{prefix} HTTP/TLS Step {s_idx}/{total_steps}...")
                        matched_note = ""
                        if f_spec.lower().startswith("click:"):
                            btn_lbl = f_spec.split(":", 1)[1].strip()
                            f_url, matched_lbl = _pick_button_or_link_by_text(last_body, last_final, btn_lbl, visited=visited)
                            if not f_url:
                                f_url = _extract_meta_refresh(last_body, last_final) or _extract_js_redirect(last_body, last_final) or _pick_continue_link(last_body, last_final, visited=visited)
                            if not f_url:
                                if s_idx > 1 and step_results:
                                    step_results.append((s_idx, f"[{btn_lbl}] (HTTP Dwell) -> {last_final}", 200, 0.0, True, ""))
                                    session_ok = True
                                    break
                                step_results.append((s_idx, f_spec, "ERR: No HTML link", 0.0, False, "No clickable link in HTTP response"))
                                session_ok = False
                                break
                            matched_note = f"[{matched_lbl or btn_lbl}] -> "
                        elif f_spec == "auto":
                            f_url = _extract_meta_refresh(last_body, last_final) or _extract_js_redirect(last_body, last_final) or _pick_continue_link(last_body, last_final, visited=visited)
                            if not f_url:
                                if s_idx > 1 and step_results:
                                    session_ok = True
                                break
                        else:
                            f_url = f_spec

                        visited.add(f_url.split("#")[0].rstrip("/"))
                        need_body = (s_idx < total_steps) and (active[s_idx] == "auto" or active[s_idx].lower().startswith("click:"))
                        if need_body:
                            st, rsn, sms, body, landed_u = http_client.get(f_url, referer=cur_ref, return_body=True)
                        else:
                            st, rsn, sms, landed_u = http_client.get(f_url, referer=cur_ref, return_body=False)
                            body = ""
                        eff_u = landed_u or f_url
                        visited.add(eff_u.split("#")[0].rstrip("/"))
                        last_body = body or ""
                        last_final = eff_u
                        s_ok = isinstance(st, int) and 200 <= st < 400
                        disp_u = f"{matched_note}{eff_u}" if matched_note else eff_u
                        step_results.append((s_idx, disp_u, st, sms, s_ok, "" if s_ok else str(rsn)[:60]))
                        with _STATS_LOCK:
                            url_hits[eff_u] = url_hits.get(eff_u, 0) + 1
                            log_rows.append({
                                "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                "click_no": f"{i}-S{s_idx}",
                                "result": "SUCCESS" if s_ok else "ERROR",
                                "engine": engine, "security": sec_level, "device": device, "app": app,
                                "country": geo["country"], "locale": geo["locale"],
                                "timezone": geo["timezone"], "exit_ip": geo["ip"],
                                "url": eff_u, "referer": cur_ref,
                                "status": st, "time_ms": sms, "user_agent": ua,
                            })
                        if not s_ok:
                            session_ok = False; break
                        cur_ref = eff_u
                        if s_idx < total_steps:
                            sgap = round(random.uniform(f_min, f_max), 1)
                            if sgap > 0:
                                time.sleep(sgap)
                finally:
                    http_client.close()

            is_ok = session_ok
            with _STATS_LOCK:
                app_hits[app] = app_hits.get(app, 0) + 1
                ok_count += 1 if is_ok else 0
                fail_count += 0 if is_ok else 1
                cur_ok, cur_err = ok_count, fail_count

            last_step_url = step_results[-1][1] if step_results else active[0]
            last_hit_summary = f"{geo['country']} | {total_steps}-Step -> {short_url(last_step_url, 28)}"

            badge = f"{C.GREEN}{C.BOLD}[OK]{C.RESET}" if is_ok else f"{C.RED}{C.BOLD}[ERR]{C.RESET}"
            dev_color = C.CYAN if is_ios else C.GREEN
            burst_tag = f" {C.CYAN}[{pacer.status_label()}]{C.RESET}" if pacer else ""
            card = [
                f"{C.WHITE}{C.BOLD}[FUNNEL #{i}/{total}]{C.RESET}{burst_tag} {_engine_badge(engine, pw_headless, sec_level)} {badge}",
                f"{C.DIM}Stats  :{C.RESET} {C.GREEN}OK:{cur_ok}{C.RESET} | {C.RED}ERR:{cur_err}{C.RESET}",
                f"{C.DIM}Device :{C.RESET} {dev_color}{device}{C.RESET} | {format_app(app)}",
                f"{C.DIM}Geo/IP :{C.RESET} {GEO_COLOR}{geo['ip']} ({geo['country']} | {geo['locale']}){C.RESET}",
                f"{C.DIM}Referer:{C.RESET} {C.YELLOW}{short_url(init_ref, url_len)}{C.RESET}",
            ]
            for s_idx, f_url, st, sms, s_ok, s_err in step_results:
                sc = C.GREEN if s_ok else C.RED
                card.append(f"{C.DIM}Step {s_idx} :{C.RESET} {sc}{st}{C.RESET} {C.DIM}({sms}ms){C.RESET} {C.CYAN}{short_url(f_url, url_len)}{C.RESET}")
            render_session_card(card, shaded=(i % 2 == 0))

        else:
            url = random.choice(urls)
            if engine == "playwright":
                visit_timeout = 120.0 + float(dw_max)
                status, reason, ms, final_visited = _run_with_watchdog(
                    playwright_visit_url,
                    visit_timeout,
                    ("ERR: WatchdogTimeout", "Browser visit timed out", round(visit_timeout * 1000, 1), url),
                    url, headers,
                    geo=geo, proxy_url=proxy_url,
                    dwell_min=dw_min, dwell_max=dw_max,
                    headless=pw_headless, is_ios=is_ios,
                    device_profile=device_profile,
                    sec_level=sec_level,
                )
            else:
                _hc = HttpSessionClient(headers, proxy_url=proxy_url, timeout=16)
                try:
                    status, reason, ms, final_visited = _hc.get(url, referer=init_ref, return_body=False)
                finally:
                    _hc.close()

            if not (isinstance(status, int) and 200 <= status < 400) and len(proxies) > 1:
                alt_proxies = [p for p in proxies if p != proxy_url]
                if alt_proxies:
                    retry_proxy = random.choice(alt_proxies)
                    set_live_status(f"{prefix} Retrying with backup proxy...")
                    if engine == "playwright":
                        visit_timeout = 120.0 + float(dw_max)
                        status, reason, ms, final_visited = _run_with_watchdog(
                            playwright_visit_url,
                            visit_timeout,
                            ("ERR: WatchdogTimeout", "Retry visit timed out", round(visit_timeout * 1000, 1), url),
                            url, headers,
                            geo=geo, proxy_url=retry_proxy,
                            dwell_min=dw_min, dwell_max=dw_max,
                            headless=pw_headless, is_ios=is_ios,
                            device_profile=device_profile,
                            sec_level=sec_level,
                        )
                    else:
                        _hc_r = HttpSessionClient(headers, proxy_url=retry_proxy, timeout=16)
                        try:
                            status, reason, ms, final_visited = _hc_r.get(url, referer=init_ref, return_body=False)
                        finally:
                            _hc_r.close()

            is_ok = isinstance(status, int) and 200 <= status < 400
            with _STATS_LOCK:
                url_hits[final_visited] = url_hits.get(final_visited, 0) + 1
                app_hits[app] = app_hits.get(app, 0) + 1
                ok_count += 1 if is_ok else 0
                fail_count += 0 if is_ok else 1
                cur_ok, cur_err = ok_count, fail_count
                log_rows.append({
                    "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "click_no": i, "result": "SUCCESS" if is_ok else "ERROR",
                    "engine": engine, "security": sec_level, "device": device, "app": app,
                    "country": geo["country"], "locale": geo["locale"],
                    "timezone": geo["timezone"], "exit_ip": geo["ip"],
                    "url": final_visited, "referer": init_ref,
                    "status": status, "time_ms": ms, "user_agent": ua,
                })

            last_hit_summary = f"{geo['country']} | {app} ({status})"
            badge = f"{C.GREEN}{C.BOLD}[OK]{C.RESET}" if is_ok else f"{C.RED}{C.BOLD}[ERR]{C.RESET}"
            s_color = C.GREEN if is_ok else C.RED
            dev_color = C.CYAN if is_ios else C.GREEN
            burst_tag = f" {C.CYAN}[{pacer.status_label()}]{C.RESET}" if pacer else ""
            card = [
                f"{C.WHITE}{C.BOLD}[#{i}/{total}]{C.RESET}{burst_tag} {_engine_badge(engine, pw_headless, sec_level)} {badge} {s_color}HTTP {status}{C.RESET} {C.DIM}({ms}ms){C.RESET}",
                f"{C.DIM}Stats  :{C.RESET} {C.GREEN}OK:{cur_ok}{C.RESET} | {C.RED}ERR:{cur_err}{C.RESET}",
                f"{C.DIM}Device :{C.RESET} {dev_color}{device}{C.RESET} | {format_app(app)}",
                f"{C.DIM}Geo/IP :{C.RESET} {GEO_COLOR}{geo['ip']} ({geo['country']} | {geo['locale']}){C.RESET}",
                f"{C.DIM}Referer:{C.RESET} {C.YELLOW}{short_url(init_ref, url_len)}{C.RESET}",
                f"{C.DIM}Target :{C.RESET} {C.CYAN}{short_url(final_visited, url_len)}{C.RESET}",
            ]
            render_session_card(card, shaded=(i % 2 == 0))

        with _STATS_LOCK:
            done_now = ok_count + fail_count
            if is_ok:
                consecutive_errors = 0
            else:
                consecutive_errors += 1
            save_resume_state({
                "cfg": cfg, "done": done_now, "total": total,
                "ok_count": ok_count, "fail_count": fail_count,
                "url_hits": url_hits, "app_hits": app_hits,
            })

        tg_live.update(done_now, ok_count, fail_count, f"Completed {done_now}/{total}", last_info=last_hit_summary, force=True)
        return is_ok, last_hit_summary

    try:
        idx_cursor = start_idx
        while idx_cursor <= total:
            next_overrides = _REMOTE_CTRL.consume_next_session_overrides()
            if next_overrides.get("stop_requested") or _REMOTE_CTRL.is_force_stopped():
                run_stop_ev.set()
            if "pw_headless" in next_overrides:
                pw_headless = bool(next_overrides["pw_headless"])
                cfg["pw_headless"] = pw_headless
                engine_label = f"Playwright ({'Headless' if pw_headless else 'Visible'} | {sec_level.upper()})" if engine == "playwright" else engine_label
            if "security_level" in next_overrides:
                sec_level = str(next_overrides["security_level"]).lower()
                cfg["security_level"] = sec_level
                engine_label = f"Playwright ({'Headless' if pw_headless else 'Visible'} | {sec_level.upper()})" if engine == "playwright" else engine_label
            if "workers" in next_overrides:
                workers = 2 if _safe_int(next_overrides["workers"], 1, min_v=1, max_v=2) >= 2 else 1
                cfg["workers"] = workers
            if "raw_delay" in next_overrides and not pacer:
                cfg["raw_delay"] = str(next_overrides["raw_delay"])
                min_d, max_d = parse_delay(cfg["raw_delay"])
            if "traffic_source" in next_overrides:
                traffic_source = _normalize_source_choice(next_overrides["traffic_source"])
                cfg["traffic_source"] = traffic_source
                app_schedule = build_app_schedule(total, forced_source=traffic_source)

            _REMOTE_CTRL.update_runtime_snapshot(
                active=True, mode=mode_name, engine=engine_label,
                pw_headless=pw_headless, security_level=sec_level,
                traffic_source=traffic_source, workers=workers, raw_delay=cfg.get("raw_delay", DEFAULT_DELAY), done=idx_cursor - 1,
                total=total, ok=ok_count, fail=fail_count,
                status_text=f"Session {idx_cursor}/{total} active",
            )

            if _REMOTE_CTRL.wait_if_paused(f"Hit {idx_cursor}/{total}"):
                run_stop_ev.set()
            if _check_user_stop(run_stop_ev):
                with _UI_LOCK:
                    print(f"\n{C.YELLOW}{C.BOLD}--- Stopped by User (progress saved) ---{C.RESET}")
                break

            batch_size = min(workers, total - idx_cursor + 1)
            if batch_size == 1:
                tg_live.update(idx_cursor - 1, ok_count, fail_count, f"[{idx_cursor}/{total}] Running task...")
                _, last_hit_summary = status_step(
                    f"[{idx_cursor}/{total}] Initializing...",
                    _run_single_task,
                    idx_cursor,
                    app_schedule[idx_cursor - 1],
                )
                if _check_user_stop(run_stop_ev):
                    with _UI_LOCK:
                        print(f"\n{C.YELLOW}{C.BOLD}--- Full Stop triggered via Telegram ---{C.RESET}")
                    break
                if pacer:
                    pacer.record_step()
            else:
                batch_indices = list(range(idx_cursor, idx_cursor + batch_size))
                tg_live.update(idx_cursor - 1, ok_count, fail_count, f"Running {batch_size} parallel tasks ({batch_indices[0]}-{batch_indices[-1]}/{total})...")
                with _UI_LOCK:
                    print(f"{C.CYAN}⚡ Running {batch_size} parallel tasks: #{batch_indices[0]}..#{batch_indices[-1]}{C.RESET}")
                last_hit_summary = ""
                with ThreadPoolExecutor(max_workers=batch_size) as pool:
                    futures = {
                        pool.submit(_run_single_task, bi, app_schedule[bi - 1], f"W{w_i + 1}"): bi
                        for w_i, bi in enumerate(batch_indices)
                    }
                    for fut in as_completed(futures):
                        _, hit_s = fut.result()
                        if hit_s:
                            last_hit_summary = hit_s
                        if pacer:
                            pacer.record_step()

            idx_cursor += batch_size

            if consecutive_errors >= 5:
                action = _handle_consecutive_errors_prompt(engine, consecutive_errors)
                consecutive_errors = 0
                if action == "switch_urllib":
                    engine = "urllib"
                    cfg["engine"] = "urllib"
                    print(f"  {C.GREEN}[SWITCHED]{C.RESET} Now running in Fast HTTP (urllib) mode.\n")
                elif action == "stop":
                    run_stop_ev.set()
                    break

            if idx_cursor <= total:
                if _REMOTE_CTRL.wait_if_paused("Before next hit cooldown"):
                    break
                done_so_far = idx_cursor - 1
                if pacer:
                    w_type, wait = pacer.next_wait(total - done_so_far)
                    if wait > 0:
                        print("")
                        if wait_with_progress(
                            wait, w_type.capitalize(), stop_event=run_stop_ev,
                            on_tick=lambda rem, pct: tg_live.update(done_so_far, ok_count, fail_count, f"Waiting ({w_type}): {_fmt_time(rem).strip()} left...", last_info=last_hit_summary)
                        ):
                            break
                else:
                    wait = round(random.uniform(min_d, max_d), 1)
                    if wait > 0:
                        print("")
                        if wait_with_progress(
                            wait, "Next click", stop_event=run_stop_ev,
                            on_tick=lambda rem, pct: tg_live.update(done_so_far, ok_count, fail_count, f"Cooldown: {_fmt_time(rem).strip()} left...", last_info=last_hit_summary)
                        ):
                            break

        completed_cleanly = not run_stop_ev.is_set()
    except KeyboardInterrupt:
        print(f"\n{C.YELLOW}--- Interrupted (progress saved) ---{C.RESET}")
    except BaseException as run_err:
        import traceback
        print(f"\n{C.RED}{C.BOLD}[RUN CRASH GUARD]{C.RESET} {run_err}\n")
        traceback.print_exc()
        try:
            input(f"\n{C.YELLOW}Press Enter to see summary...{C.RESET}")
        except Exception:
            pass

    if completed_cleanly or _REMOTE_CTRL.is_force_stopped():
        clear_resume_state()
    summary_info = print_summary(
        ok_count, fail_count, app_hits, url_hits, log_rows,
        elapsed_sec=time.perf_counter() - start_ts,
    )
    avg_ms = summary_info["avg_ms"] if isinstance(summary_info, dict) else float(summary_info or 0.0)
    if isinstance(summary_info, dict):
        summary_info["mode"] = mode_name
        summary_info["engine"] = engine_label
        summary_info["proxy"] = proxy_txt
        summary_info["total_target"] = total
    log_info(f"Session finished: done={ok_count + fail_count}/{total} ok={ok_count} fail={fail_count} avg_ms={avg_ms}")
    tg_live.finish(ok_count + fail_count, ok_count, fail_count, avg_ms=avg_ms, summary_data=summary_info)


# ==============================================================================
# MAIN
# ==============================================================================
def _post_run_prompt():
    """Waits briefly or lets either Enter (local) OR Telegram remote launch/stop trigger the next action."""
    if "_REMOTE_CTRL" in globals() and _REMOTE_CTRL.is_force_stopped():
        _REMOTE_CTRL.clear_force_stop()
        return True
    if os.name != "nt":
        try:
            ans = input(f"\n{C.CYAN}Press Enter for Main Menu {C.DIM}(or 'q' to exit){C.CYAN}: {C.RESET}").strip().lower()
            return ans not in ("q", "quit", "exit")
        except (EOFError, KeyboardInterrupt):
            return False
    import msvcrt
    with _UI_LOCK:
        sys.stdout.write(f"\n{C.CYAN}Press Enter for Main Menu {C.DIM}(or 'q' to exit | Telegram Remote Active){C.CYAN}: {C.RESET}")
        sys.stdout.flush()
    while True:
        if _REMOTE_CTRL.consume_yes_signal():
            with _UI_LOCK:
                sys.stdout.write("\n")
                sys.stdout.flush()
            return True
        with _REMOTE_CTRL._lock:
            has_remote_job = _REMOTE_CTRL._pending_launch_cfg is not None
        if has_remote_job or _REMOTE_CTRL.is_force_stopped():
            _REMOTE_CTRL.clear_force_stop()
            with _UI_LOCK:
                sys.stdout.write("\n")
                sys.stdout.flush()
            return True
        if msvcrt.kbhit():
            ch = msvcrt.getwch()
            with _UI_LOCK:
                sys.stdout.write("\n")
                sys.stdout.flush()
            return ch.lower() != "q"
        time.sleep(0.1)


def _poll_ask_with_remote(color, label, default="", allow_back=False, allow_remote_job=False):
    """Non-blocking prompt supporting local keyboard, Telegram Yes/No buttons, and remote launches."""
    parts = []
    if default != "":
        parts.append(f"Enter={default}")
    if allow_back:
        parts.append("#=Back")
    hint = f" {C.DIM}[{' | '.join(parts)}]{C.RESET}" if parts else ""
    with _UI_LOCK:
        sys.stdout.write(f"{color}{label}{C.RESET}{hint}: ")
        sys.stdout.flush()

    if os.name == "nt":
        import msvcrt
        buf = []
        while True:
            dec = _REMOTE_CTRL.consume_resume_decision()
            if dec == "yes":
                with _UI_LOCK:
                    sys.stdout.write("y [via Telegram Yes]\n")
                    sys.stdout.flush()
                return "y"
            if dec == "no":
                with _UI_LOCK:
                    sys.stdout.write("n [via Telegram No]\n")
                    sys.stdout.flush()
                return "n"
            if allow_remote_job:
                with _REMOTE_CTRL._lock:
                    has_job = _REMOTE_CTRL._pending_launch_cfg is not None
                if has_job:
                    with _UI_LOCK:
                        sys.stdout.write("\n")
                        sys.stdout.flush()
                    return "__REMOTE_JOB__"
            if _REMOTE_CTRL.consume_yes_signal():
                chosen = str(default) if default != "" else "y"
                with _UI_LOCK:
                    sys.stdout.write(f"{chosen} [via Telegram Yes]\n")
                    sys.stdout.flush()
                return chosen
            if msvcrt.kbhit():
                ch = msvcrt.getwch()
                if ch in ("\r", "\n"):
                    with _UI_LOCK:
                        sys.stdout.write("\n")
                        sys.stdout.flush()
                    val = "".join(buf).strip()
                    if allow_back and val.lower() in ("#", "b", "back"):
                        return BACK_TOKEN
                    return val if val != "" else str(default)
                elif ch == "\x08":
                    if buf:
                        buf.pop()
                        with _UI_LOCK:
                            sys.stdout.write("\b \b")
                            sys.stdout.flush()
                else:
                    buf.append(ch)
                    with _UI_LOCK:
                        sys.stdout.write(ch)
                        sys.stdout.flush()
            time.sleep(0.08)
    else:
        while True:
            dec = _REMOTE_CTRL.consume_resume_decision()
            if dec == "yes":
                print("y [via Telegram Yes]")
                return "y"
            if dec == "no":
                print("n [via Telegram No]")
                return "n"
            if allow_remote_job:
                with _REMOTE_CTRL._lock:
                    has_job = _REMOTE_CTRL._pending_launch_cfg is not None
                if has_job:
                    print("")
                    return "__REMOTE_JOB__"
            if _REMOTE_CTRL.consume_yes_signal():
                chosen = str(default) if default != "" else "y"
                print(f"{chosen} [via Telegram Yes]")
                return chosen
            r, _, _ = select.select([sys.stdin], [], [], 0.15)
            if r:
                val = sys.stdin.readline().strip()
                if allow_back and val.lower() in ("#", "b", "back"):
                    return BACK_TOKEN
                return val if val != "" else str(default)


# The public release repository is fixed in the application; users never need to enter repository details.
UPDATE_RELEASE_OWNER = "pobitradev"
UPDATE_RELEASE_REPO = "bullettool-releases"
UPDATE_RELEASE_BRANCH = "main"
UPDATE_MANIFEST_URL = (
    f"https://raw.githubusercontent.com/{UPDATE_RELEASE_OWNER}/"
    f"{UPDATE_RELEASE_REPO}/{UPDATE_RELEASE_BRANCH}/latest.json"
)
UPDATE_NOTICE_CACHE_FILE = os.path.join(BASE_DIR, "update_notice_cache.json")


def _version_tuple(value):
    nums = re.findall(r"\\d+", str(value or ""))
    return tuple(int(x) for x in nums[:4]) or (0,)


def _read_update_manifest():
    req = urllib.request.Request(
        UPDATE_MANIFEST_URL,
        headers={"User-Agent": "TrafficSimulator-Updater", "Cache-Control": "no-cache"},
    )
    with _tg_urlopen(req, timeout=12) as resp:
        raw = resp.read().decode("utf-8")
    data = json.loads(raw)
    if not isinstance(data, dict) or not data.get("version") or not data.get("filename"):
        raise ValueError("Invalid update manifest")
    data["download_url"] = (
        f"https://raw.githubusercontent.com/{UPDATE_RELEASE_OWNER}/"
        f"{UPDATE_RELEASE_REPO}/{UPDATE_RELEASE_BRANCH}/"
        f"{urllib.parse.quote(str(data['filename']), safe='')}"
    )
    return data


def check_github_update_available(gh_cfg=None):
    try:
        manifest = _read_update_manifest()
        remote_ver = str(manifest.get("version", "")).strip()
        has_update = _version_tuple(remote_ver) > _version_tuple(SCRIPT_VERSION)
        return {
            "ok": True,
            "update_available": has_update,
            "current_version": SCRIPT_VERSION,
            "remote_version": remote_ver,
            "download_url": manifest["download_url"],
            "sha256": str(manifest.get("sha256", "")).lower(),
            "changelog": manifest.get("changelog") if isinstance(manifest.get("changelog"), list) else [],
            "message": "New update available" if has_update else "Already on latest version",
        }
    except Exception as ex:
        return {
            "ok": False,
            "update_available": False,
            "current_version": SCRIPT_VERSION,
            "remote_version": "unavailable",
            "download_url": "",
            "message": f"Could not check for updates: {str(ex)[:130]}",
        }


def download_and_apply_github_update(gh_cfg=None, progress_callback=None):
    """Download, verify, back up, and safely install the published script."""
    info = check_github_update_available()
    if not info.get("ok"):
        return False, info.get("message", "Update check failed"), None
    if not info.get("update_available"):
        return False, "You already have the latest version.", None

    dl_url = info.get("download_url") or ""
    try:
        req = urllib.request.Request(
            dl_url,
            headers={"User-Agent": "TrafficSimulator-Updater", "Cache-Control": "no-cache"},
        )
        chunks = []
        received = 0
        with _tg_urlopen(req, timeout=30) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                chunks.append(chunk)
                received += len(chunk)
                if progress_callback:
                    pct = int(received * 100 / total) if total else min(99, int(received / (received + 262144) * 100))
                    progress_callback(min(99, pct), received, total)
        payload = b"".join(chunks)
        expected_hash = info.get("sha256") or ""
        actual_hash = hashlib.sha256(payload).hexdigest()
        if expected_hash and actual_hash.lower() != expected_hash.lower():
            raise ValueError("Update verification failed (SHA-256 mismatch)")
        new_code = payload.decode("utf-8-sig")
        if "def main(" not in new_code or len(new_code) < 5000:
            raise ValueError("Downloaded update is incomplete")
        ast.parse(new_code)
        if ('SCRIPT_VERSION = "' + str(info.get("remote_version")) + '"') not in new_code:
            raise ValueError("Version does not match update manifest")

        target_name = os.path.basename(urllib.parse.urlsplit(dl_url).path)
        if not target_name.endswith(".py") or not target_name.startswith("traffic_simulator_hybrid-"):
            raise ValueError("Unexpected update filename")
        target_path = os.path.join(BASE_DIR, target_name)
        tmp_path = target_path + ".download"
        with open(tmp_path, "wb") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        # Keep the current script as a rollback copy; never touch user data/config files.
        current_path = os.path.abspath(__file__)
        backup_path = current_path + ".backup"
        if os.path.isfile(current_path) and not os.path.exists(backup_path):
            shutil.copy2(current_path, backup_path)
        os.replace(tmp_path, target_path)
        if progress_callback:
            progress_callback(100, received, total or received)
        return True, f"Updated to version {info.get('remote_version')}.", target_path
    except Exception as ex:
        try:
            if 'tmp_path' in locals() and os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass
        return False, f"Update failed: {str(ex)[:150]}", None


def _notify_update_if_available():
    """Send one Telegram notification per new version without repeating it on every launch."""
    try:
        if not _REMOTE_CTRL.enabled:
            return
        info = check_github_update_available()
        if not info.get("ok") or not info.get("update_available"):
            return
        last_seen = ""
        try:
            with open(UPDATE_NOTICE_CACHE_FILE, "r", encoding="utf-8") as f:
                last_seen = str(json.load(f).get("version", ""))
        except Exception:
            pass
        if last_seen == info.get("remote_version"):
            return
        with open(UPDATE_NOTICE_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump({"version": info.get("remote_version")}, f)
        changes = info.get("changelog") or []
        change_text = "\\n".join(f"• {_tg_esc(x)}" for x in changes[:6])
        markup = {"inline_keyboard": [[{"text": "🔄 Update", "callback_data": "nav:gh_update"}]]}
        send_telegram_message(
            _REMOTE_CTRL.tg["bot_token"], _REMOTE_CTRL.tg["chat_id"],
            "🆕 <b>New Update Available</b>\\n"
            f"Version: <code>{_tg_esc(info.get('remote_version'))}</code>\\n\\n"
            f"{change_text}\\n\\nOpen Update to review and install.",
            reply_markup=markup,
        )
    except Exception:
        pass


def trigger_self_restart(target_script_path=None):
    script_p = target_script_path or os.path.abspath(__file__)
    try:
        _REMOTE_CTRL.stop_background(clean_chat=False)
    except Exception:
        pass
    os.execv(sys.executable, [sys.executable, script_p])

def main():
    _ensure_termux_nodejs_path()
    _REMOTE_CTRL.start_background()
    if _REMOTE_CTRL.enabled:
        threading.Thread(target=lambda: (time.sleep(3.0), _notify_update_if_available()), daemon=True).start()
    env_tag = "Android Termux" if _is_termux_env() else "Desktop PC"
    print_section(f"TRAFFIC SIMULATOR HYBRID v{SCRIPT_VERSION}", C.CYAN)
    lib_ok, browser_ok, _ = get_playwright_status()
    pw_tag = f"{C.GREEN}Ready{C.RESET}" if (lib_ok and browser_ok) else f"{C.YELLOW}Setup Needed{C.RESET}"
    tls_tag = f"{C.GREEN}TLS/JA3 ON{C.RESET}" if CURL_CFFI_AVAILABLE else f"{C.DIM}Standard HTTP{C.RESET}"
    tg_tag = f"{C.GREEN}LIVE & READY{C.RESET}" if _REMOTE_CTRL.enabled else f"{C.DIM}Not Configured{C.RESET}"
    print(f"  {C.WHITE}Env      :{C.RESET} {C.CYAN}{env_tag}{C.RESET} | HTTP ({tls_tag}) | PW ({pw_tag})")
    print(f"  {C.WHITE}Telegram :{C.RESET} {tg_tag} {C.DIM}(Full Button Control Active){C.RESET}")
    print(f"  {C.WHITE}Sources  :{C.RESET} {format_app('Facebook')}, {format_app('Instagram')}, {format_app('TikTok')}, {format_app('Messenger')}, {format_app('X')}")
    print(f"{C.CYAN}" + "=" * term_width() + f"{C.RESET}\n")

    versions = auto_update_versions()

    pending = load_resume_state()
    if pending and _safe_int(pending.get("done", 0), 0) < _safe_int(pending.get("total", 0), 0):
        done_n = pending["done"]
        tot_n = pending["total"]
        print(f"{C.YELLOW}{C.BOLD}[ AUTO-RESUME ]{C.RESET} {done_n}/{tot_n} clicks completed previously.")
        _REMOTE_CTRL.set_resume_prompt_active(done_n, tot_n)
        ans = _poll_ask_with_remote(C.YELLOW, "Resume previous session? (y/n)", "y")
        if ans.lower() in ("y", "yes", "1"):
            execute_run(versions, pending["cfg"], resume_state=pending)
            if not _post_run_prompt():
                return
        else:
            clear_resume_state()

    while True:
        st = load_settings()
        engine = st["engine"]
        pw_headless = st["pw_headless"]
        sec_level = st["security_level"]
        workers = st["workers"]
        t_source = st.get("traffic_source", "auto")
        src_badge = short_source_badge(t_source)

        remote_cfg = _REMOTE_CTRL.consume_launch_cfg()
        if remote_cfg:
            st_r = load_settings()
            ov_r = _REMOTE_CTRL.consume_next_session_overrides()
            remote_cfg["engine"] = st_r["engine"]
            remote_cfg["pw_headless"] = ov_r.get("pw_headless", st_r["pw_headless"])
            remote_cfg["security_level"] = ov_r.get("security_level", st_r["security_level"])
            remote_cfg["workers"] = ov_r.get("workers", remote_cfg.get("workers", st_r["workers"]))
            if "raw_delay" in ov_r:
                remote_cfg["raw_delay"] = ov_r["raw_delay"]
            remote_cfg["traffic_source"] = ov_r.get("traffic_source", st_r.get("traffic_source", "auto"))
            execute_run(versions, remote_cfg)
            continue

        last_cfg = load_last_config()
        profiles = load_profiles()
        with _REMOTE_CTRL._lock:
            cur_st_txt = _REMOTE_CTRL._runtime_snapshot.get("status_text", "")
        keep_st_txt = cur_st_txt if cur_st_txt.startswith(("Completed:", "Stopped")) else "At Main Menu"
        _REMOTE_CTRL.update_runtime_snapshot(
            active=False, mode="MENU", engine=engine.upper(),
            pw_headless=pw_headless, security_level=sec_level,
            traffic_source=t_source, status_text=keep_st_txt,
        )
        with _REMOTE_CTRL._lock:
            if _REMOTE_CTRL._screen not in (
                "settings", "set_social", "pw_setup", "proxy_mgr", "proxy_region",
                "profiles", "profile_detail", "profile_del_confirm", "smart_sub", "wizard",
                "pc_info", "cfg_overview", "app_controls", "ctrl_confirm", "logs_diag", "net_status", "help_cmds"
            ):
                _REMOTE_CTRL._screen = "main"
        _REMOTE_CTRL.render_screen()

        print(f"{C.YELLOW}{C.BOLD}[ MAIN MENU ]{C.RESET}  {_engine_badge(engine, pw_headless, sec_level)} {C.DIM}(Src:{src_badge} | W:{workers}){C.RESET}\n")
        menu = [
            f"  {C.GREEN}{C.BOLD}[1]{C.RESET} Direct URL Mode",
            f"  {C.CYAN}{C.BOLD}[2]{C.RESET} Multi-Step Custom Funnel Mode",
            f"  {C.MAGENTA}{C.BOLD}[3]{C.RESET} Smart Mode {C.DIM}(Smart Burst & Schedule){C.RESET}",
            f"  {C.MAGENTA}{C.BOLD}[P]{C.RESET} Profiles (Saved Presets: {len(profiles)})",
            f"  {C.BLUE}{C.BOLD}[S]{C.RESET} Settings (Security, Social Browser, Display, Setup)",
        ]
        if last_cfg:
            menu.append(f"  {C.CYAN}{C.BOLD}[R]{C.RESET} Re-run Last ({last_cfg['total']} clicks)")
        menu.append(f"  {C.DIM}[Q] Exit{C.RESET}")
        reveal_lines(menu, delay=0.02)
        print("")

        raw_mode = _poll_ask_with_remote(C.YELLOW, "Choose Option", "2", allow_remote_job=True)
        if raw_mode == "__REMOTE_JOB__":
            continue
        mode = raw_mode.upper()

        if mode in ("Q", "QUIT", "EXIT"):
            print(f"  {C.YELLOW}[EXIT]{C.RESET} Stopping script & cleaning Telegram chat...\n")
            _REMOTE_CTRL.stop_background(clean_chat=True)
            sys.exit(0)
        if mode == "S":
            open_settings_menu()
            continue
        if mode == "P":
            prof_cfg = open_profiles_menu()
            if prof_cfg:
                execute_run(versions, prof_cfg)
                if not _post_run_prompt():
                    break
            continue
        if mode == "R" and last_cfg:
            last_cfg["engine"] = engine
            last_cfg["pw_headless"] = pw_headless
            last_cfg["security_level"] = sec_level
            last_cfg["workers"] = workers
            last_cfg["traffic_source"] = t_source
            execute_run(versions, last_cfg)
            if not _post_run_prompt():
                break
            continue

        cfg = None
        try:
            if mode == "1":
                cfg = setup_run_config(engine=engine, pw_headless=pw_headless, sec_level=sec_level, workers=workers, traffic_source=t_source)
            elif mode == "2":
                cfg = setup_funnel_config(engine=engine, pw_headless=pw_headless, sec_level=sec_level, workers=workers, traffic_source=t_source)
            elif mode == "3":
                cfg = setup_smart_mode_config(engine=engine, pw_headless=pw_headless, sec_level=sec_level, workers=workers, traffic_source=t_source)
            else:
                print(f"  {C.RED}Invalid option selected.{C.RESET}\n")
                continue
        except KeyboardInterrupt:
            print(f"\n  {C.DIM}Setup cancelled.{C.RESET}\n")
            continue

        if cfg == BACK_TOKEN or cfg is None:
            continue

        try:
            execute_run(versions, cfg)
        except BaseException as ex_err:
            import traceback
            print(f"\n{C.RED}{C.BOLD}[EXECUTION ERROR]{C.RESET} {ex_err}")
            traceback.print_exc()

        if not _post_run_prompt():
            break


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n{C.YELLOW}Interrupted. Cleaning Telegram chat & exiting...{C.RESET}")
    except BaseException as e:
        print(f"\n{C.RED}[FATAL ERROR]{C.RESET} {e}")
        import traceback
        traceback.print_exc()
    finally:
        _graceful_shutdown_cleanup()