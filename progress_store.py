"""Multi-layer progress persistence for Streamlit local & streamlit.app free tier.

Layers:
1. URL query param (?p=...) using compact zlib+base64url codec (zero setup, survives refresh & cloud reboot).
2. Browser localStorage bridge (auto-restores ?p=... if reopened without query string).
3. Local JSON file data/progress.json (atomic write, safe try/except on read-only cloud FS).
4. Optional free GitHub Gist sync configured via st.secrets (GIST_TOKEN + GIST_ID).
"""

from __future__ import annotations

import base64
import json
import math
import os
import zlib
from datetime import datetime
from pathlib import Path
from typing import Any

import requests

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
PROGRESS_PATH = DATA_DIR / "progress.json"

LOCAL_STORAGE_KEY = "pldc_quiz_p_v1"
VALID_OPTS = set("ABCDE")


def default_progress() -> dict[str, Any]:
    return {
        "answers": {},      # qid -> {selected, is_correct, attempts, timestamp}
        "bookmarks": [],    # list[str]
        "last_qid": None,   # str | None
        "last_exam": None,  # int | None (1..18)
        "last_idx": 0,      # int
        "mock_history": [], # list[{timestamp, score, total, pct, filter_desc}]
    }


def _b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64u_decode(text: str) -> bytes:
    pad = "=" * ((4 - len(text) % 4) % 4)
    return base64.urlsafe_b64decode((text + pad).encode("ascii"))


def encode_state(progress: dict[str, Any], all_qs: list[dict[str, Any]]) -> str:
    """Encode answers, bookmarks, and resume position into a compact URL-safe token."""
    answers: dict[str, Any] = progress.get("answers", {})
    bookmarks: set[str] = set(progress.get("bookmarks", []))

    # 1 char per question in canonical order: '0' (unanswered) or 'A'..'E'
    ans_chars = []
    for q in all_qs:
        rec = answers.get(q["id"])
        sel = rec.get("selected") if isinstance(rec, dict) else None
        if sel in VALID_OPTS and sel in q.get("options", {}):
            ans_chars.append(sel)
        else:
            ans_chars.append("0")
    ans_raw = "".join(ans_chars).encode("ascii")
    ans_b64 = _b64u_encode(zlib.compress(ans_raw, level=9))

    # Bitmask for bookmarks
    bm_len = max(1, math.ceil(len(all_qs) / 8))
    bm_bytes = bytearray(bm_len)
    for i, q in enumerate(all_qs):
        if q["id"] in bookmarks:
            bm_bytes[i // 8] |= 1 << (i % 8)
    bm_b64 = _b64u_encode(zlib.compress(bytes(bm_bytes), level=9))

    parts = ["v1", ans_b64, bm_b64]
    last_exam = progress.get("last_exam")
    last_idx = progress.get("last_idx")
    if isinstance(last_exam, int) and last_exam > 0:
        parts.append(f"e{last_exam}")
    if isinstance(last_idx, int) and last_idx >= 0:
        parts.append(f"i{last_idx}")
    return ".".join(parts)


def decode_state(token: str | None, all_qs: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Decode a URL-safe token back into a progress dict. Returns None on invalid input."""
    if not token or not isinstance(token, str):
        return None
    token = token.strip()
    parts = token.split(".")
    if len(parts) < 3 or parts[0] != "v1":
        return None
    try:
        ans_raw = zlib.decompress(_b64u_decode(parts[1])).decode("ascii")
        bm_bytes = zlib.decompress(_b64u_decode(parts[2]))
    except Exception:
        return None

    # Allow slight length mismatch gracefully (e.g. if future questions are added)
    now = datetime.now().isoformat(timespec="seconds")
    answers: dict[str, dict[str, Any]] = {}
    n = min(len(ans_raw), len(all_qs))
    for i in range(n):
        ch = ans_raw[i]
        if ch in VALID_OPTS:
            q = all_qs[i]
            if ch in q.get("options", {}):
                answers[q["id"]] = {
                    "selected": ch,
                    "is_correct": ch == q["correct"],
                    "attempts": 1,
                    "timestamp": now,
                }

    bookmarks: list[str] = []
    for i, q in enumerate(all_qs):
        byte_i = i // 8
        if byte_i < len(bm_bytes) and (bm_bytes[byte_i] & (1 << (i % 8))):
            bookmarks.append(q["id"])

    last_exam = None
    last_idx = 0
    for extra in parts[3:]:
        if extra.startswith("e") and extra[1:].isdigit():
            last_exam = int(extra[1:])
        elif extra.startswith("i") and extra[1:].isdigit():
            last_idx = int(extra[1:])

    prog = default_progress()
    prog["answers"] = answers
    prog["bookmarks"] = bookmarks
    prog["last_exam"] = last_exam
    prog["last_idx"] = last_idx
    return prog


def merge_progress(base: dict[str, Any], incoming: dict[str, Any]) -> dict[str, Any]:
    """Merge two progress dicts cleanly without losing answered questions or bookmarks."""
    out = default_progress()
    base_ans = base.get("answers", {}) if isinstance(base.get("answers"), dict) else {}
    inc_ans = incoming.get("answers", {}) if isinstance(incoming.get("answers"), dict) else {}

    merged_ans = dict(base_ans)
    for qid, rec in inc_ans.items():
        if not isinstance(rec, dict) or not rec.get("selected"):
            continue
        if qid not in merged_ans:
            merged_ans[qid] = rec
        else:
            b_ts = str(merged_ans[qid].get("timestamp", ""))
            i_ts = str(rec.get("timestamp", ""))
            if i_ts > b_ts:
                merged_ans[qid] = rec
    out["answers"] = merged_ans

    bm_set = set(base.get("bookmarks", [])) | set(incoming.get("bookmarks", []))
    out["bookmarks"] = sorted(bm_set)

    out["last_qid"] = incoming.get("last_qid") or base.get("last_qid")
    out["last_exam"] = incoming.get("last_exam") or base.get("last_exam")
    out["last_idx"] = incoming.get("last_idx", base.get("last_idx", 0))

    # Deduplicate mock_history by (timestamp, score, total)
    seen_hist = set()
    merged_hist = []
    for h in list(base.get("mock_history", [])) + list(incoming.get("mock_history", [])):
        if not isinstance(h, dict):
            continue
        key = (h.get("timestamp"), h.get("score"), h.get("total"))
        if key not in seen_hist:
            seen_hist.add(key)
            merged_hist.append(h)
    out["mock_history"] = merged_hist[-50:]
    return out


# ---------------------------------------------------------------------------
# Layer 3: Local JSON file
# ---------------------------------------------------------------------------
def load_local_file() -> dict[str, Any]:
    if not PROGRESS_PATH.exists():
        return default_progress()
    try:
        data = json.loads(PROGRESS_PATH.read_text(encoding="utf-8"))
        base = default_progress()
        if isinstance(data, dict):
            base.update(data)
        if not isinstance(base.get("answers"), dict):
            base["answers"] = {}
        if not isinstance(base.get("bookmarks"), list):
            base["bookmarks"] = []
        if not isinstance(base.get("mock_history"), list):
            base["mock_history"] = []
        return base
    except Exception:
        return default_progress()


def save_local_file(progress: dict[str, Any]) -> bool:
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        tmp_path = PROGRESS_PATH.with_suffix(".json.tmp")
        tmp_path.write_text(
            json.dumps(progress, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(tmp_path, PROGRESS_PATH)
        return True
    except OSError:
        return False


# ---------------------------------------------------------------------------
# Layer 4: Optional Free GitHub Gist Sync (via st.secrets)
# ---------------------------------------------------------------------------
def get_gist_config(secrets: Any) -> tuple[str | None, str | None]:
    try:
        token = secrets.get("GIST_TOKEN")
        gist_id = secrets.get("GIST_ID")
        if token and gist_id:
            return str(token).strip(), str(gist_id).strip()
    except Exception:
        pass
    return None, None


def load_from_gist(token: str, gist_id: str) -> dict[str, Any] | None:
    try:
        resp = requests.get(
            f"https://api.github.com/gists/{gist_id}",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
            },
            timeout=5,
        )
        if resp.status_code != 200:
            return None
        files = resp.json().get("files", {})
        entry = files.get("pldc_progress.json") or files.get("progress.json")
        if not entry or "content" not in entry:
            return None
        data = json.loads(entry["content"])
        if isinstance(data, dict) and isinstance(data.get("answers"), dict):
            return data
    except Exception:
        return None
    return None


def save_to_gist(token: str, gist_id: str, progress: dict[str, Any]) -> tuple[bool, str]:
    try:
        payload = {
            "files": {
                "pldc_progress.json": {
                    "content": json.dumps(progress, ensure_ascii=False, indent=2)
                }
            }
        }
        resp = requests.patch(
            f"https://api.github.com/gists/{gist_id}",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
            },
            json=payload,
            timeout=5,
        )
        if resp.status_code == 200:
            return True, "Đã đồng bộ lên GitHub Gist"
        return False, f"Gist HTTP {resp.status_code}"
    except Exception as exc:
        return False, f"Lỗi mạng Gist: {exc}"


# ---------------------------------------------------------------------------
# Combined Browser Helper: Anti-Pull-to-Refresh + localStorage Bridge
# ---------------------------------------------------------------------------
def build_browser_bridge_html(token: str, has_url_param: bool) -> str:
    """Return a single lightweight zero-height HTML/JS script that handles:
    1. Anti-pull-to-refresh on iPhone 15 Safari / Chrome (touchmove guard at scrollTop <= 0).
    2. Persisting progress token into parent window.localStorage.
    3. Auto-restoring ?p=<token> from localStorage on cold load when URL has no ?p=.
    """
    safe_token = json.dumps(token or "")
    has_p_js = "true" if has_url_param else "false"
    ls_key = json.dumps(LOCAL_STORAGE_KEY)
    return f"""
<script>
(function() {{
  try {{
    var pWin = window.parent;
    var pDoc = pWin.document;

    // 1. iPhone 15 / Mobile Anti-Pull-to-Refresh guard (idempotent)
    if (!pWin.__pldcTouchGuard) {{
      pWin.__pldcTouchGuard = true;
      var startY = 0;

      function getScrollParent(el) {{
        while (el && el !== pDoc.body && el !== pDoc.documentElement) {{
          try {{
            var st = pWin.getComputedStyle(el);
            var oy = st.overflowY;
            if ((oy === 'auto' || oy === 'scroll') && el.scrollHeight > el.clientHeight) {{
              return el;
            }}
          }} catch (_) {{}}
          el = el.parentElement;
        }}
        return pDoc.querySelector('[data-testid="stMain"]')
            || pDoc.querySelector('[data-testid="stAppViewContainer"]')
            || pDoc.scrollingElement
            || pDoc.documentElement;
      }}

      pDoc.addEventListener('touchstart', function(e) {{
        if (e.touches && e.touches.length === 1) {{
          startY = e.touches[0].clientY;
        }}
      }}, {{ passive: true }});

      pDoc.addEventListener('touchmove', function(e) {{
        if (!e.touches || e.touches.length !== 1) return;
        var curY = e.touches[0].clientY;
        var dy = curY - startY;
        if (dy > 0) {{
          var sp = getScrollParent(e.target);
          var scrollTop = sp ? sp.scrollTop : 0;
          if (scrollTop <= 0 && e.cancelable) {{
            e.preventDefault();
          }}
        }}
      }}, {{ passive: false }});
    }}

    // 2. localStorage persistence bridge
    var KEY = {ls_key};
    var tok = {safe_token};
    var hasUrlP = {has_p_js};
    var ls = pWin.localStorage;
    var ss = pWin.sessionStorage;

    if (tok && tok.length > 5) {{
      ls.setItem(KEY, tok);
    }} else if (!hasUrlP && !ss.getItem('pldc_ls_restored')) {{
      var saved = ls.getItem(KEY);
      if (saved && saved.startsWith('v1.')) {{
        ss.setItem('pldc_ls_restored', '1');
        var url = new URL(pWin.location.href);
        if (!url.searchParams.get('p')) {{
          url.searchParams.set('p', saved);
          pWin.location.replace(url.toString());
        }}
      }}
    }}
  }} catch (err) {{
    // Cross-origin restriction fallback: URL ?p= and JSON backup still work
  }}
}})();
</script>
"""
