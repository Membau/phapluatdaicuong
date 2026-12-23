import json
import random
from datetime import datetime
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

import progress_store as ps

# ---------------------------------------------------------------------------
# Paths & Constants
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
QUESTIONS_PATH = DATA_DIR / "questions.json"
EXAMS_PATH = DATA_DIR / "exams_40.json"
STUDY_GUIDE_PATH = DATA_DIR / "on_tap_261.md"

MODE_EXAMS = "📝 Bộ đề"
MODE_STUDY = "📚 Ôn tập 261"
MODE_PRACTICE = "📖 Luyện tập"
MODE_MOCK = "🎯 Thi thử"
ALL_MODES = [MODE_EXAMS, MODE_STUDY, MODE_PRACTICE, MODE_MOCK]

STATUS_OPTIONS = [
    "Tất cả",
    "Chưa làm",
    "Làm sai",
    "Đã đánh dấu ⭐",
    "Đã làm đúng",
]


# ---------------------------------------------------------------------------
# Cached Data Loaders (auto-invalidate when file mtime/size changes)
# ---------------------------------------------------------------------------
def _file_sig(path: Path) -> tuple[int, int]:
    try:
        st_info = path.stat()
        return (st_info.st_mtime_ns, st_info.st_size)
    except OSError:
        return (0, 0)


@st.cache_data(show_spinner=False)
def _load_json_cached(path_str: str, sig: tuple[int, int]) -> list[dict]:
    path = Path(path_str)
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


@st.cache_data(show_spinner=False)
def _load_text_cached(path_str: str, sig: tuple[int, int]) -> str:
    path = Path(path_str)
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def load_questions() -> list[dict]:
    return _load_json_cached(str(QUESTIONS_PATH), _file_sig(QUESTIONS_PATH))


def load_exams() -> list[dict]:
    return _load_json_cached(str(EXAMS_PATH), _file_sig(EXAMS_PATH))


def load_study_guide() -> str:
    return _load_text_cached(str(STUDY_GUIDE_PATH), _file_sig(STUDY_GUIDE_PATH))


# ---------------------------------------------------------------------------
# Progress Sync Coordinator (4 Layers)
# ---------------------------------------------------------------------------
def init_progress(all_qs: list[dict]) -> dict:
    """Hydrate progress on cold session start from URL ?p=, local file, and optional Gist."""
    base = ps.load_local_file()

    # Layer 1: URL ?p=
    url_token = st.query_params.get("p")
    has_url_p = bool(url_token)
    if url_token:
        dec = ps.decode_state(url_token, all_qs)
        if dec:
            base = ps.merge_progress(base, dec)
    st.session_state["_had_url_p"] = has_url_p

    # Layer 4: Optional GitHub Gist
    gist_tok, gist_id = ps.get_gist_config(st.secrets)
    st.session_state["_gist_enabled"] = bool(gist_tok and gist_id)
    if gist_tok and gist_id and not st.session_state.get("_gist_loaded"):
        st.session_state["_gist_loaded"] = True
        remote = ps.load_from_gist(gist_tok, gist_id)
        if remote:
            base = ps.merge_progress(base, remote)

    return base


def persist_progress(progress: dict, all_qs: list[dict], push_gist: bool = False) -> str:
    """Persist progress to URL ?p=, local file, and optionally GitHub Gist. Returns token."""
    tok = ps.encode_state(progress, all_qs)

    # Layer 1: URL query param (zero-setup persistence on streamlit.app & iPhone reload)
    try:
        if progress.get("answers") or progress.get("bookmarks"):
            if st.query_params.get("p") != tok:
                st.query_params["p"] = tok
        else:
            if "p" in st.query_params:
                del st.query_params["p"]
    except Exception:
        pass

    # Layer 3: Local JSON file (safe no-op if cloud FS is read-only)
    ps.save_local_file(progress)

    # Layer 4: Optional GitHub Gist
    if push_gist:
        gist_tok, gist_id = ps.get_gist_config(st.secrets)
        if gist_tok and gist_id:
            ok, msg = ps.save_to_gist(gist_tok, gist_id, progress)
            st.session_state["_last_gist_msg"] = msg if ok else f"⚠️ {msg}"

    st.session_state["_current_token"] = tok if (progress.get("answers") or progress.get("bookmarks")) else ""
    return tok


# ---------------------------------------------------------------------------
# Responsive CSS + iPhone 15 Anti-Pull-to-Refresh Styling
# ---------------------------------------------------------------------------
def inject_css() -> None:
    st.markdown(
        """
        <style>
        /* Anti-pull-to-refresh on iPhone 15 Safari / Chrome */
        html, body {
            overscroll-behavior-y: none !important;
            overscroll-behavior: none !important;
            overflow-x: clip;
        }
        .stApp,
        [data-testid="stAppViewContainer"],
        [data-testid="stMain"],
        [data-testid="stMainBlockContainer"] {
            overscroll-behavior-y: none !important;
            overscroll-behavior: none !important;
            -webkit-overflow-scrolling: touch;
        }
        body {
            touch-action: pan-y;
        }
        .block-container {
            padding-top: 4.5rem !important;
            padding-bottom: 4.5rem;
            max-width: 960px;
        }
        /* Hide Streamlit default footer/menu noise */
        footer { visibility: hidden; }
        /* Prevent iOS Safari auto-zoom on input focus */
        input, select, textarea {
            font-size: 16px !important;
        }

        /* Question Card */
        .q-card {
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 16px;
            padding: 1.15rem 1.3rem;
            margin-bottom: 0.9rem;
            box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
        }
        .q-badges {
            display: flex;
            flex-wrap: wrap;
            gap: 0.4rem;
            margin-bottom: 0.65rem;
            align-items: center;
        }
        .badge {
            display: inline-block;
            padding: 0.22rem 0.62rem;
            border-radius: 999px;
            font-size: 0.76rem;
            font-weight: 600;
            line-height: 1.3;
        }
        .badge-num { background: #dbeafe; color: #1e40af; }
        .badge-src { background: #f1f5f9; color: #334155; }
        .badge-topic { background: #ede9fe; color: #5b21b6; }
        .badge-tf { background: #fef3c7; color: #92400e; }
        .badge-done { background: #dcfce7; color: #166534; }
        .badge-doing { background: #fef3c7; color: #92400e; }
        .badge-todo { background: #f1f5f9; color: #475569; }
        .q-text {
            font-size: 1.07rem;
            font-weight: 600;
            color: #0f172a;
            line-height: 1.62;
            margin: 0;
        }

        /* Touch-friendly Radio Option Cards */
        div[role="radiogroup"] {
            gap: 0.5rem !important;
        }
        div[role="radiogroup"] > label {
            background: #ffffff;
            border: 1.5px solid #cbd5e1;
            border-radius: 12px;
            padding: 0.78rem 0.95rem !important;
            margin: 0 !important;
            min-height: 48px;
            align-items: flex-start !important;
            cursor: pointer;
            transition: border-color 0.15s ease, background 0.15s ease;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
        }
        div[role="radiogroup"] > label:hover {
            border-color: #2563eb;
            background: #eff6ff;
        }
        div[role="radiogroup"] > label p {
            font-size: 0.98rem !important;
            line-height: 1.48 !important;
            color: #0f172a !important;
        }

        /* Exam Overview Card */
        .exam-card {
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 14px;
            padding: 0.95rem 1.05rem 0.7rem 1.05rem;
            margin-bottom: 0.45rem;
            box-shadow: 0 1px 4px rgba(15, 23, 42, 0.04);
        }
        .exam-title {
            font-size: 1.04rem;
            font-weight: 700;
            color: #0f172a;
            margin-bottom: 0.2rem;
        }
        .exam-sub {
            font-size: 0.82rem;
            color: #475569;
            margin-bottom: 0.4rem;
        }
        .exam-stat {
            font-size: 0.84rem;
            color: #1e293b;
            font-weight: 600;
        }

        /* Explanation Panels */
        .exp-box {
            border-radius: 12px;
            padding: 0.85rem 1rem;
            margin: 0.48rem 0;
            border-left: 5px solid #94a3b8;
            background: #f8fafc;
            color: #1e293b;
            line-height: 1.55;
        }
        .exp-correct {
            background: #ecfdf5;
            border: 1px solid #a7f3d0;
            border-left: 5px solid #10b981;
        }
        .exp-wrong-picked {
            background: #fef2f2;
            border: 1px solid #fecaca;
            border-left: 5px solid #ef4444;
        }
        .exp-wrong-other {
            background: #fffbeb;
            border: 1px solid #fde68a;
            border-left: 5px solid #f59e0b;
        }
        .exp-title {
            font-weight: 700;
            margin-bottom: 0.25rem;
            font-size: 0.95rem;
        }
        .exp-reason {
            font-size: 0.92rem;
            color: #334155;
        }
        .summary-box {
            background: #eff6ff;
            border: 1px solid #bfdbfe;
            border-left: 5px solid #2563eb;
            border-radius: 10px;
            padding: 0.85rem 1rem;
            margin: 0.6rem 0;
            color: #1e3a8a;
            line-height: 1.55;
        }
        .note-box {
            background: #fff7ed;
            border: 1px solid #fed7aa;
            border-left: 5px solid #ea580c;
            border-radius: 10px;
            padding: 0.7rem 0.95rem;
            margin: 0.5rem 0;
            color: #9a3412;
            font-size: 0.89rem;
            line-height: 1.5;
        }
        .legend-dot {
            display: inline-block;
            width: 10px;
            height: 10px;
            border-radius: 3px;
            margin-right: 4px;
            vertical-align: middle;
        }
        .stButton > button {
            min-height: 44px;
            border-radius: 10px;
            font-weight: 600;
        }

        /* Mobile (iPhone 15: 393px width) */
        @media (max-width: 768px) {
            .block-container {
                padding-top: 4rem !important;
                padding-left: 0.75rem !important;
                padding-right: 0.75rem !important;
                padding-bottom: 5rem !important;
            }
            .q-card {
                padding: 0.95rem 1rem;
                border-radius: 14px;
            }
            .q-text {
                font-size: 1rem;
                line-height: 1.55;
            }
            div[role="radiogroup"] > label {
                padding: 0.72rem 0.85rem !important;
                min-height: 46px;
            }
            div[role="radiogroup"] > label p {
                font-size: 0.95rem !important;
            }
            .stButton > button {
                min-height: 46px;
                font-size: 0.93rem;
                padding: 0.45rem 0.6rem;
            }
            h1 { font-size: 1.45rem !important; }
            h2 { font-size: 1.25rem !important; }
            h3 { font-size: 1.1rem !important; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def inject_browser_bridge() -> None:
    tok = st.session_state.get("_current_token", "")
    has_p = bool(st.session_state.get("_had_url_p", False))
    components.html(
        ps.build_browser_bridge_html(tok, has_p),
        height=0,
        scrolling=False,
    )


# ---------------------------------------------------------------------------
# Reusable UI Components
# ---------------------------------------------------------------------------
def escape_html(text: str) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def render_question_card(q: dict, display_idx: int, total: int, extra_badge: str = "") -> None:
    src_label = escape_html(q.get("source", ""))
    if len(q.get("sources", [])) > 1:
        src_label += f" (+{len(q['sources']) - 1} nguồn)"
    badges = []
    if extra_badge:
        badges.append(f'<span class="badge badge-num">{escape_html(extra_badge)}</span>')
    badges.append(f'<span class="badge badge-num">Câu {display_idx}/{total}</span>')
    badges.append(f'<span class="badge badge-topic">📚 {escape_html(q.get("topic", "Khác"))}</span>')
    badges.append(f'<span class="badge badge-src">📄 {src_label}</span>')
    if q.get("type") == "true_false":
        badges.append('<span class="badge badge-tf">Đúng / Sai</span>')
    html = (
        '<div class="q-card">'
        f'<div class="q-badges">{"".join(badges)}</div>'
        f'<p class="q-text">{escape_html(q["question"])}</p>'
        '</div>'
    )
    st.markdown(html, unsafe_allow_html=True)


def render_explanation_panel(q: dict, selected_key: str | None) -> None:
    correct_key = q["correct"]
    is_correct = selected_key == correct_key
    exp = q.get("explanation", {})
    summary = exp.get("summary", "")
    opt_exps = exp.get("options", {})
    note = (q.get("note") or "").strip()

    if selected_key is None:
        st.warning(f"⚪ Bạn chưa chọn đáp án. Đáp án đúng là **{correct_key}**.")
    elif is_correct:
        st.success(f"✅ **Chính xác!** Đáp án đúng là **{correct_key}**.")
    else:
        st.error(
            f"❌ **Chưa chính xác!** Bạn đã chọn **{selected_key}**, đáp án đúng là **{correct_key}**."
        )

    if summary:
        st.markdown(
            f'<div class="summary-box"><strong>💡 Kiến thức trọng tâm:</strong> {escape_html(summary)}</div>',
            unsafe_allow_html=True,
        )

    if note:
        st.markdown(
            f'<div class="note-box"><strong>⚠️ Lưu ý pháp lý / nguồn đề:</strong> {escape_html(note)}</div>',
            unsafe_allow_html=True,
        )

    st.markdown("#### 🔍 Giải thích chi tiết từng đáp án")
    for key, opt_text in q["options"].items():
        reason = opt_exps.get(key, "")
        if key == correct_key:
            css_cls = "exp-box exp-correct"
            tag = "✅ Đáp án đúng"
            if selected_key == key:
                tag += " (Bạn đã chọn)"
        elif key == selected_key:
            css_cls = "exp-box exp-wrong-picked"
            tag = "❌ Bạn đã chọn — Sai"
        else:
            css_cls = "exp-box exp-wrong-other"
            tag = "❌ Sai"

        st.markdown(
            f'<div class="{css_cls}">'
            f'<div class="exp-title">{tag} · {escape_html(key)}. {escape_html(opt_text)}</div>'
            f'<div class="exp-reason">{escape_html(reason)}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )


def render_question_grid(
    qs: list[dict],
    current_idx: int,
    answers: dict,
    bookmarks: set[str],
    key_prefix: str = "grid",
    cols_per_row: int = 8,
) -> int | None:
    st.markdown(
        '<div style="font-size:0.82rem; color:#475569; margin-bottom:0.5rem;">'
        '<span class="legend-dot" style="background:#2563eb;"></span>Đang xem &nbsp; '
        '<span class="legend-dot" style="background:#16a34a;"></span>Đúng &nbsp; '
        '<span class="legend-dot" style="background:#dc2626;"></span>Sai &nbsp; '
        '<span class="legend-dot" style="background:#cbd5e1;"></span>Chưa làm &nbsp; '
        '⭐ Đánh dấu'
        '</div>',
        unsafe_allow_html=True,
    )
    page_size = 80
    total = len(qs)
    total_pages = max(1, (total + page_size - 1) // page_size)
    default_page = min(current_idx // page_size, total_pages - 1)
    if total_pages > 1:
        page = st.selectbox(
            "Trang câu hỏi",
            options=list(range(total_pages)),
            index=default_page,
            format_func=lambda p: f"Câu {p * page_size + 1} – {min((p + 1) * page_size, total)}",
            key=f"{key_prefix}_page",
        )
    else:
        page = 0

    start = page * page_size
    end = min(start + page_size, total)
    clicked_idx = None
    for row_start in range(start, end, cols_per_row):
        cols = st.columns(cols_per_row)
        for j in range(cols_per_row):
            idx = row_start + j
            if idx >= end:
                break
            q = qs[idx]
            qid = q["id"]
            ans = answers.get(qid)
            star = "⭐" if qid in bookmarks else ""
            if idx == current_idx:
                icon = "🔵"
            elif ans is not None:
                icon = "🟢" if ans.get("is_correct") else "🔴"
            else:
                icon = ""
            label = f"{idx + 1}{icon}{star}"
            if cols[j].button(
                label,
                key=f"{key_prefix}_btn_{idx}_{qid}",
                use_container_width=True,
                type="primary" if idx == current_idx else "secondary",
            ):
                clicked_idx = idx
    return clicked_idx


# ---------------------------------------------------------------------------
# Sidebar (Stats + Persistence / Sync + Filters)
# ---------------------------------------------------------------------------
def render_sidebar(all_qs: list[dict], progress: dict, active_mode: str) -> list[dict]:
    answers = progress["answers"]
    bookmarks = set(progress["bookmarks"])
    total_all = len(all_qs)
    answered_all = sum(1 for q in all_qs if q["id"] in answers)
    correct_all = sum(
        1 for q in all_qs if q["id"] in answers and answers[q["id"]].get("is_correct")
    )
    wrong_all = answered_all - correct_all
    acc = (correct_all / answered_all * 100) if answered_all > 0 else 0.0

    with st.sidebar:
        st.title("⚖️ Quiz PLĐC")
        c1, c2 = st.columns(2)
        c1.metric("Đã làm", f"{answered_all}/{total_all}")
        c2.metric("Tỷ lệ đúng", f"{acc:.1f}%")
        c3, c4 = st.columns(2)
        c3.metric("Đúng ✅", correct_all)
        c4.metric("Sai ❌", wrong_all)
        st.progress(answered_all / total_all if total_all else 0.0)
        st.caption(f"⭐ Đánh dấu: **{len(bookmarks)}** câu")

        filtered = all_qs
        if active_mode == MODE_PRACTICE:
            st.divider()
            st.subheader(f"🔎 Bộ lọc {len(all_qs)} câu")
            sources = ["Tất cả"] + sorted({q["source"] for q in all_qs})
            topics = ["Tất cả"] + sorted({q.get("topic", "Khác") for q in all_qs})
            sel_source = st.selectbox("Bộ đề gốc", sources, key="flt_source")
            sel_topic = st.selectbox("Chủ đề", topics, key="flt_topic")
            sel_status = st.selectbox("Trạng thái", STATUS_OPTIONS, key="flt_status")
            keyword = st.text_input("Tìm từ khóa", placeholder="VD: di chúc, án treo...", key="flt_kw")

            if sel_source != "Tất cả":
                filtered = [q for q in filtered if sel_source in q.get("sources", [q["source"]])]
            if sel_topic != "Tất cả":
                filtered = [q for q in filtered if q.get("topic") == sel_topic]
            if sel_status == "Chưa làm":
                filtered = [q for q in filtered if q["id"] not in answers]
            elif sel_status == "Làm sai":
                filtered = [
                    q for q in filtered if q["id"] in answers and not answers[q["id"]].get("is_correct")
                ]
            elif sel_status == "Đã đánh dấu ⭐":
                filtered = [q for q in filtered if q["id"] in bookmarks]
            elif sel_status == "Đã làm đúng":
                filtered = [
                    q for q in filtered if q["id"] in answers and answers[q["id"]].get("is_correct")
                ]
            if keyword.strip():
                kw = keyword.strip().lower()
                filtered = [
                    q
                    for q in filtered
                    if kw in q["question"].lower()
                    or any(kw in v.lower() for v in q["options"].values())
                ]
            st.caption(f"Khớp bộ lọc: **{len(filtered)}** câu")

        st.divider()
        st.subheader("☁️ Lưu & Đồng bộ tiến trình")
        gist_on = st.session_state.get("_gist_enabled", False)
        if gist_on:
            st.success("✅ Tự động lưu: URL + Trình duyệt + GitHub Gist")
            if st.button("☁️ Đồng bộ Gist ngay", use_container_width=True):
                persist_progress(progress, all_qs, push_gist=True)
                st.toast(st.session_state.get("_last_gist_msg", "Đã đồng bộ!"))
        else:
            st.info("✅ Tự động lưu: **URL (`?p=...`) + Trình duyệt (`localStorage`)**\n\nKéo tải lại hoặc đóng tab trên iPhone 15 vẫn giữ nguyên tiến trình.")

        with st.expander("📲 Mã đồng bộ nhanh (iPhone ↔ PC)"):
            cur_tok = ps.encode_state(progress, all_qs)
            st.caption("Sao chép mã này (hoặc copy thẳng đường link trên thanh địa chỉ) gửi sang thiết bị khác:")
            st.code(cur_tok, language=None)
            paste_tok = st.text_input(
                "Dán mã đồng bộ từ thiết bị khác",
                placeholder="v1.eJz...",
                key="sync_code_input",
            )
            if st.button("Áp dụng mã đồng bộ", disabled=not paste_tok.strip(), use_container_width=True):
                dec = ps.decode_state(paste_tok.strip(), all_qs)
                if dec:
                    merged = ps.merge_progress(progress, dec)
                    st.session_state["progress"] = merged
                    persist_progress(merged, all_qs, push_gist=True)
                    st.success(f"Đã gộp thành công! Hiện có {len(merged['answers'])} câu đã làm.")
                    st.rerun()
                else:
                    st.error("Mã không hợp lệ. Kiểm tra lại nhé MemBau!")

        with st.expander("💾 Sao lưu / Khôi phục JSON"):
            st.download_button(
                "⬇ Tải progress.json",
                data=json.dumps(progress, ensure_ascii=False, indent=2),
                file_name=f"pldc_progress_{datetime.now().strftime('%Y%m%d_%H%M')}.json",
                mime="application/json",
                use_container_width=True,
            )
            uploaded = st.file_uploader("⬆ Khôi phục từ JSON", type=["json"], key="upload_progress")
            if uploaded is not None and st.button("Áp dụng file đã tải", use_container_width=True):
                try:
                    loaded = json.loads(uploaded.getvalue().decode("utf-8"))
                    if isinstance(loaded, dict) and isinstance(loaded.get("answers"), dict):
                        merged = ps.merge_progress(ps.default_progress(), loaded)
                        st.session_state["progress"] = merged
                        persist_progress(merged, all_qs, push_gist=True)
                        st.success("Đã khôi phục tiến trình!")
                        st.rerun()
                    else:
                        st.error("File JSON không đúng định dạng.")
                except Exception as e:
                    st.error(f"Lỗi đọc file: {e}")

        with st.expander("🗑️ Đặt lại tiến trình"):
            st.warning("Xóa toàn bộ câu đã làm và đánh dấu.")
            confirm = st.checkbox("Tôi chắc chắn muốn xóa toàn bộ", key="confirm_reset")
            if st.button("Xóa tiến trình", disabled=not confirm, use_container_width=True):
                fresh = ps.default_progress()
                st.session_state["progress"] = fresh
                st.session_state["practice_idx"] = 0
                st.session_state["exam_q_idx"] = 0
                st.session_state["retry_ids"] = set()
                persist_progress(fresh, all_qs, push_gist=True)
                st.rerun()

    return filtered


# ---------------------------------------------------------------------------
# Mode 1: 18 Balanced 40-Question Exams
# ---------------------------------------------------------------------------
def render_exams_mode(all_qs: list[dict], exams: list[dict], progress: dict) -> None:
    if not exams:
        st.error("Không tìm thấy `data/exams_40.json`. Hãy chạy `scripts/build_exams.py`.")
        return

    q_map = {q["id"]: q for q in all_qs}
    answers = progress["answers"]
    bookmarks = set(progress["bookmarks"])
    active_exam_num = st.session_state.get("active_exam_num")

    # Overview Grid of Exams
    if active_exam_num is None:
        hcmut_exams = [e for e in exams if e.get("group") == "hcmut_261"]
        other_exams = [e for e in exams if e.get("group") != "hcmut_261"]

        def _render_exam_cards(group_exams: list[dict]) -> None:
            for row_start in range(0, len(group_exams), 2):
                cols = st.columns(2)
                for j in range(2):
                    i = row_start + j
                    if i >= len(group_exams):
                        break
                    ex = group_exams[i]
                    qids = ex["question_ids"]
                    answered_cnt = sum(1 for qid in qids if qid in answers)
                    correct_cnt = sum(1 for qid in qids if qid in answers and answers[qid].get("is_correct"))
                    total = len(qids)
                    pct = answered_cnt / total if total else 0.0

                    if answered_cnt == total:
                        badge = '<span class="badge badge-done">✅ Hoàn thành</span>'
                        btn_label = f"Xem lại {ex['title']}"
                    elif answered_cnt > 0:
                        badge = '<span class="badge badge-doing">⏳ Đang làm</span>'
                        btn_label = f"Làm tiếp {ex['title']}"
                    else:
                        badge = '<span class="badge badge-todo">Mới</span>'
                        btn_label = f"Bắt đầu {ex['title']}"

                    with cols[j]:
                        st.markdown(
                            '<div class="exam-card">'
                            '<div style="display:flex; justify-content:space-between; align-items:center;">'
                            f'<div class="exam-title">{escape_html(ex["title"])}</div>{badge}</div>'
                            f'<div class="exam-sub">{escape_html(ex["subtitle"])}</div>'
                            f'<div class="exam-stat">Đã làm: {answered_cnt}/{total} &nbsp;·&nbsp; Đúng: {correct_cnt}/{answered_cnt if answered_cnt else total}</div>'
                            '</div>',
                            unsafe_allow_html=True,
                        )
                        st.progress(pct)
                        if st.button(btn_label, key=f"open_exam_{ex['id']}", use_container_width=True):
                            st.session_state["active_exam_num"] = ex["number"]
                            first_un = next((idx for idx, qid in enumerate(qids) if qid not in answers), 0)
                            st.session_state["exam_q_idx"] = first_un
                            st.session_state["exam_full_submitted"] = False
                            progress["last_exam"] = ex["number"]
                            progress["last_idx"] = first_un
                            persist_progress(progress, all_qs)
                            st.rerun()

        if hcmut_exams:
            st.markdown(f"## 🎓 Bộ {len(hcmut_exams)} Đề Mẫu, Giống Mẫu SP1007 & Khái Niệm HCMUT")
            st.caption("Gồm đề thi thật SP1007 HK211 Ca 3, 5 đề giống mẫu SP1007 và 2 đề nặng khái niệm (40 câu / 50 phút) · Giải thích chi tiết từng đáp án A/B/C/D.")
            done_h = sum(1 for ex in hcmut_exams if sum(1 for qid in ex["question_ids"] if qid in answers) == len(ex["question_ids"]))
            st.success(f"Tiến độ bộ đề mẫu & giống mẫu: **{done_h}/{len(hcmut_exams)}** đề hoàn thành.")
            _render_exam_cards(hcmut_exams)
            st.divider()

        st.markdown(f"## 📝 Bộ {len(other_exams)} Đề Tổng Hợp 40 Câu")
        st.caption(f"Ngân hàng hiện hành: {len(all_qs)} câu (647 câu gốc + 120 câu HK261 + 40 câu thật SP1007 HK211 + 80 câu giống mẫu SP1007 + 80 câu khái niệm).")
        done_exams = sum(1 for ex in other_exams if sum(1 for qid in ex["question_ids"] if qid in answers) == len(ex["question_ids"]))
        st.info(f"Tiến độ bộ đề tổng hợp: **{done_exams}/{len(other_exams)}** đề hoàn thành.")
        _render_exam_cards(other_exams)
        return

    # Inside Selected Exam
    ex = next((e for e in exams if e["number"] == active_exam_num), exams[0])
    exam_qs = [q_map[qid] for qid in ex["question_ids"] if qid in q_map]
    total = len(exam_qs)
    ans_cnt = sum(1 for q in exam_qs if q["id"] in answers)
    cor_cnt = sum(1 for q in exam_qs if q["id"] in answers and answers[q["id"]].get("is_correct"))

    hdr1, hdr2 = st.columns([1.2, 2.8])
    with hdr1:
        if st.button("⬅ Danh sách bộ đề", use_container_width=True):
            st.session_state["active_exam_num"] = None
            st.rerun()
    with hdr2:
        st.markdown(f"### {ex['title']} · {ans_cnt}/{total} câu (Đúng {cor_cnt})")

    full_sheet_label = f"📄 Làm trọn đề {total} câu rồi nộp"
    sub_mode = st.radio(
        "Cách làm đề:",
        ["⚡ Giải thích ngay từng câu", full_sheet_label],
        horizontal=True,
        key=f"exam_submode_{ex['id']}",
    )

    if sub_mode == "⚡ Giải thích ngay từng câu":
        idx = max(0, min(int(st.session_state.get("exam_q_idx", 0)), total - 1))
        st.session_state["exam_q_idx"] = idx
        q = exam_qs[idx]
        qid = q["id"]
        retry_ids: set[str] = st.session_state.setdefault("retry_ids", set())

        # Quick bar
        t1, t2 = st.columns([2.2, 1.3])
        with t1:
            st.progress((idx + 1) / total)
        with t2:
            is_bm = qid in bookmarks
            if st.button(
                "★ Bỏ dấu" if is_bm else "☆ Đánh dấu",
                key=f"ex_bm_{qid}",
                use_container_width=True,
            ):
                if is_bm:
                    progress["bookmarks"] = [b for b in progress["bookmarks"] if b != qid]
                else:
                    progress["bookmarks"].append(qid)
                persist_progress(progress, all_qs, push_gist=True)
                st.rerun()

        render_question_card(q, idx + 1, total, extra_badge=ex["title"])

        ans_record = answers.get(qid)
        is_locked = ans_record is not None and qid not in retry_ids
        opt_keys = list(q["options"].keys())
        def_idx = None
        if ans_record and ans_record.get("selected") in opt_keys and qid not in retry_ids:
            def_idx = opt_keys.index(ans_record["selected"])

        choice = st.radio(
            "Chọn đáp án của bạn:",
            options=opt_keys,
            index=def_idx,
            format_func=lambda k: f"{k}. {q['options'][k]}",
            key=f"ex_rad_{ex['id']}_{qid}_{1 if qid in retry_ids else 0}",
            disabled=is_locked,
            label_visibility="collapsed",
        )

        # Mobile-friendly 2x2 or 4-col navigation
        n1, n2 = st.columns(2)
        with n1:
            if not is_locked:
                if st.button(
                    "✅ Kiểm tra đáp án",
                    type="primary",
                    disabled=choice is None,
                    use_container_width=True,
                    key=f"ex_check_{qid}",
                ):
                    prev_att = ans_record.get("attempts", 0) if ans_record else 0
                    progress["answers"][qid] = {
                        "selected": choice,
                        "is_correct": choice == q["correct"],
                        "attempts": prev_att + 1,
                        "timestamp": datetime.now().isoformat(timespec="seconds"),
                    }
                    progress["last_exam"] = ex["number"]
                    progress["last_idx"] = idx
                    retry_ids.discard(qid)
                    persist_progress(progress, all_qs, push_gist=True)
                    st.rerun()
            else:
                if st.button("🔄 Làm lại câu này", use_container_width=True, key=f"ex_retry_{qid}"):
                    retry_ids.add(qid)
                    st.rerun()
        with n2:
            if st.button(
                "Câu tiếp ➡",
                disabled=idx >= total - 1,
                use_container_width=True,
                type="primary" if is_locked and idx < total - 1 else "secondary",
                key=f"ex_next_{qid}",
            ):
                st.session_state["exam_q_idx"] = idx + 1
                progress["last_exam"] = ex["number"]
                progress["last_idx"] = idx + 1
                persist_progress(progress, all_qs)
                st.rerun()

        n3, n4 = st.columns(2)
        with n3:
            if st.button("⬅ Câu trước", disabled=idx == 0, use_container_width=True, key=f"ex_prev_{qid}"):
                st.session_state["exam_q_idx"] = idx - 1
                st.rerun()
        with n4:
            next_un = next((i for i in range(idx + 1, total) if exam_qs[i]["id"] not in answers), None)
            if next_un is None:
                next_un = next((i for i in range(0, idx) if exam_qs[i]["id"] not in answers), None)
            if st.button(
                "⏭ Câu chưa làm",
                disabled=next_un is None,
                use_container_width=True,
                key=f"ex_nextun_{qid}",
            ):
                st.session_state["exam_q_idx"] = next_un
                st.rerun()

        if is_locked and ans_record is not None:
            st.divider()
            render_explanation_panel(q, ans_record.get("selected"))

        st.divider()
        with st.expander(f"🗂️ Bảng câu hỏi {ex['title']} ({ans_cnt}/{total})", expanded=False):
            clicked = render_question_grid(exam_qs, idx, answers, bookmarks, key_prefix=f"exgrid_{ex['id']}", cols_per_row=8)
            if clicked is not None:
                st.session_state["exam_q_idx"] = clicked
                st.rerun()
    else:
        # Full 40-question sheet mode (every selection auto-saved to progress & URL!)
        submitted = st.session_state.get("exam_full_submitted", False)
        if not submitted:
            st.caption("Mỗi lựa chọn được tự động lưu ngay vào URL & trình duyệt — lỡ tải lại trang trên iPhone vẫn không mất bài.")
            for i, q in enumerate(exam_qs, 1):
                qid = q["id"]
                st.markdown(f"**Câu {i}.** {q['question']}")
                st.caption(f"📚 {q.get('topic', 'Khác')}")
                opt_keys = list(q["options"].keys())
                prev_sel = answers.get(qid, {}).get("selected")
                cur_idx = opt_keys.index(prev_sel) if prev_sel in opt_keys else None
                picked = st.radio(
                    f"Đáp án câu {i}",
                    options=opt_keys,
                    index=cur_idx,
                    format_func=lambda k, q=q: f"{k}. {q['options'][k]}",
                    key=f"full_{ex['id']}_{qid}",
                    label_visibility="collapsed",
                )
                if picked is not None and picked != prev_sel:
                    prev_att = answers.get(qid, {}).get("attempts", 0)
                    progress["answers"][qid] = {
                        "selected": picked,
                        "is_correct": picked == q["correct"],
                        "attempts": prev_att + 1,
                        "timestamp": datetime.now().isoformat(timespec="seconds"),
                    }
                    persist_progress(progress, all_qs)
                st.divider()

            if st.button(f"📨 Nộp bài {ex['title']} & Xem giải thích", type="primary", use_container_width=True):
                now = datetime.now().isoformat(timespec="seconds")
                score = sum(1 for q in exam_qs if q["id"] in progress["answers"] and progress["answers"][q["id"]].get("is_correct"))
                pct = (score / total * 100) if total else 0.0
                progress["mock_history"].append(
                    {
                        "timestamp": now.replace("T", " "),
                        "score": score,
                        "total": total,
                        "pct": pct,
                        "filter_desc": ex["title"],
                    }
                )
                persist_progress(progress, all_qs, push_gist=True)
                st.session_state["exam_full_submitted"] = True
                st.rerun()
        else:
            score = sum(1 for q in exam_qs if q["id"] in answers and answers[q["id"]].get("is_correct"))
            pct = (score / total * 100) if total else 0.0
            st.success(f"🎉 **Kết quả {ex['title']}: {score}/{total} câu đúng ({pct:.1f}%)**")
            c1, c2 = st.columns(2)
            only_wrong = c1.checkbox("Chỉ xem câu sai / bỏ trống", value=True)
            if c2.button("🔄 Làm lại chế độ tờ đề", use_container_width=True):
                st.session_state["exam_full_submitted"] = False
                st.rerun()
            st.divider()
            for i, q in enumerate(exam_qs, 1):
                qid = q["id"]
                sel = answers.get(qid, {}).get("selected")
                if only_wrong and sel == q["correct"]:
                    continue
                render_question_card(q, i, total, extra_badge=ex["title"])
                render_explanation_panel(q, sel)
                st.divider()


# ---------------------------------------------------------------------------
# Mode 2: Practice All Questions with Filters
# ---------------------------------------------------------------------------
def render_practice_mode(all_qs: list[dict], filtered: list[dict], progress: dict) -> None:
    st.markdown(f"## 📖 Luyện tập {len(all_qs)} câu")
    if not filtered:
        st.info("Không có câu hỏi nào khớp với bộ lọc hiện tại. MemBau thử mở thanh bên trái đổi bộ lọc nhé!")
        return

    flt_sig = (
        st.session_state.get("flt_source", "Tất cả"),
        st.session_state.get("flt_topic", "Tất cả"),
        st.session_state.get("flt_status", "Tất cả"),
        st.session_state.get("flt_kw", "").strip().lower(),
    )
    if st.session_state.get("last_flt_sig") != flt_sig:
        st.session_state["last_flt_sig"] = flt_sig
        id_to_idx = {q["id"]: i for i, q in enumerate(filtered)}
        st.session_state["practice_idx"] = id_to_idx.get(progress.get("last_qid"), 0)

    idx = max(0, min(int(st.session_state.get("practice_idx", 0)), len(filtered) - 1))
    st.session_state["practice_idx"] = idx

    q = filtered[idx]
    qid = q["id"]
    answers = progress["answers"]
    bookmarks = set(progress["bookmarks"])
    retry_ids: set[str] = st.session_state.setdefault("retry_ids", set())

    if progress.get("last_qid") != qid:
        progress["last_qid"] = qid

    jump_key = "practice_jump_input"
    st.session_state[jump_key] = idx + 1

    def _on_practice_jump() -> None:
        val = int(st.session_state.get(jump_key, 1))
        st.session_state["practice_idx"] = max(0, min(val - 1, len(filtered) - 1))

    top1, top2, top3 = st.columns([1.4, 1.4, 1.4])
    with top1:
        st.number_input(
            "Nhảy đến câu",
            min_value=1,
            max_value=len(filtered),
            step=1,
            label_visibility="collapsed",
            key=jump_key,
            on_change=_on_practice_jump,
        )
    with top2:
        st.caption(f"Câu **{idx + 1} / {len(filtered)}**")
    with top3:
        is_bm = qid in bookmarks
        if st.button(
            "★ Bỏ dấu" if is_bm else "☆ Đánh dấu",
            key=f"bm_{qid}",
            use_container_width=True,
        ):
            if is_bm:
                progress["bookmarks"] = [b for b in progress["bookmarks"] if b != qid]
            else:
                progress["bookmarks"].append(qid)
            persist_progress(progress, all_qs, push_gist=True)
            st.rerun()

    render_question_card(q, idx + 1, len(filtered), extra_badge=q["id"])

    ans_record = answers.get(qid)
    is_locked = ans_record is not None and qid not in retry_ids
    opt_keys = list(q["options"].keys())
    default_index = None
    if ans_record and ans_record.get("selected") in opt_keys and qid not in retry_ids:
        default_index = opt_keys.index(ans_record["selected"])

    choice = st.radio(
        "Chọn đáp án của bạn:",
        options=opt_keys,
        index=default_index,
        format_func=lambda k: f"{k}. {q['options'][k]}",
        key=f"radio_{qid}_{1 if qid in retry_ids else 0}",
        disabled=is_locked,
        label_visibility="collapsed",
    )

    n1, n2 = st.columns(2)
    with n1:
        if not is_locked:
            if st.button(
                "✅ Kiểm tra đáp án",
                type="primary",
                disabled=choice is None,
                use_container_width=True,
            ):
                prev_att = ans_record.get("attempts", 0) if ans_record else 0
                progress["answers"][qid] = {
                    "selected": choice,
                    "is_correct": choice == q["correct"],
                    "attempts": prev_att + 1,
                    "timestamp": datetime.now().isoformat(timespec="seconds"),
                }
                retry_ids.discard(qid)
                persist_progress(progress, all_qs, push_gist=True)
                st.rerun()
        else:
            if st.button("🔄 Làm lại câu này", use_container_width=True):
                retry_ids.add(qid)
                st.rerun()
    with n2:
        if st.button(
            "Câu tiếp ➡",
            disabled=idx >= len(filtered) - 1,
            use_container_width=True,
            type="primary" if is_locked and idx < len(filtered) - 1 else "secondary",
        ):
            st.session_state["practice_idx"] = idx + 1
            st.rerun()

    n3, n4 = st.columns(2)
    with n3:
        if st.button("⬅ Câu trước", disabled=idx == 0, use_container_width=True):
            st.session_state["practice_idx"] = idx - 1
            st.rerun()
    with n4:
        next_un = next((i for i in range(idx + 1, len(filtered)) if filtered[i]["id"] not in answers), None)
        if next_un is None:
            next_un = next((i for i in range(0, idx) if filtered[i]["id"] not in answers), None)
        if st.button("⏭ Câu chưa làm", disabled=next_un is None, use_container_width=True):
            st.session_state["practice_idx"] = next_un
            st.rerun()

    if is_locked and ans_record is not None:
        st.divider()
        render_explanation_panel(q, ans_record.get("selected"))

    st.divider()
    with st.expander("🗂️ Danh sách & trạng thái câu hỏi", expanded=False):
        clicked = render_question_grid(filtered, idx, answers, bookmarks, key_prefix="prac_grid", cols_per_row=8)
        if clicked is not None:
            st.session_state["practice_idx"] = clicked
            st.rerun()


# ---------------------------------------------------------------------------
# Mode 3: Random Mock Exam
# ---------------------------------------------------------------------------
def render_mock_mode(all_qs: list[dict], progress: dict) -> None:
    st.markdown("## 🎯 Thi thử ngẫu nhiên")
    mock_state = st.session_state.get("mock_exam")

    if not mock_state:
        c1, c2, c3 = st.columns(3)
        sources = ["Tất cả bộ đề"] + sorted({q["source"] for q in all_qs})
        topics = ["Tất cả chủ đề"] + sorted({q.get("topic", "Khác") for q in all_qs})
        n_q = c1.selectbox("Số câu hỏi", [20, 40, 60, 80], index=1)
        sel_src = c2.selectbox("Bộ đề", sources, key="mock_src")
        sel_top = c3.selectbox("Chủ đề", topics, key="mock_top")

        pool = all_qs
        if sel_src != "Tất cả bộ đề":
            pool = [q for q in pool if sel_src in q.get("sources", [q["source"]])]
        if sel_top != "Tất cả chủ đề":
            pool = [q for q in pool if q.get("topic") == sel_top]

        st.caption(f"Ngân hàng khả dụng: **{len(pool)}** câu")
        if st.button("🚀 Bắt đầu thi thử", type="primary", disabled=len(pool) == 0, use_container_width=True):
            picked = random.sample(pool, min(n_q, len(pool)))
            st.session_state["mock_exam"] = {
                "ids": [q["id"] for q in picked],
                "selections": {},
                "submitted": False,
                "filter_desc": f"{sel_src} | {sel_top}",
            }
            st.rerun()

        if progress.get("mock_history"):
            st.divider()
            st.subheader("📈 Lịch sử thi thử gần đây")
            for h in reversed(progress["mock_history"][-10:]):
                st.write(
                    f"- **{h['timestamp']}** — **{h['score']}/{h['total']}** ({h['pct']:.1f}%) · {h.get('filter_desc', '')}"
                )
        return

    q_map = {q["id"]: q for q in all_qs}
    mock_qs = [q_map[qid] for qid in mock_state["ids"] if qid in q_map]
    selections: dict[str, str] = mock_state["selections"]

    t1, t2 = st.columns([2.5, 1.5])
    t1.caption(f"Đã chọn: **{len(selections)}/{len(mock_qs)}** · {mock_state['filter_desc']}")
    if t2.button("🆕 Tạo đề khác", use_container_width=True):
        st.session_state.pop("mock_exam", None)
        st.rerun()

    if not mock_state["submitted"]:
        for i, q in enumerate(mock_qs, 1):
            qid = q["id"]
            st.markdown(f"**Câu {i}.** {q['question']}")
            st.caption(f"📄 {q['source']} · 📚 {q.get('topic', 'Khác')}")
            opt_keys = list(q["options"].keys())
            cur = selections.get(qid)
            cur_idx = opt_keys.index(cur) if cur in opt_keys else None
            picked = st.radio(
                f"Đáp án câu {i}",
                options=opt_keys,
                index=cur_idx,
                format_func=lambda k, q=q: f"{k}. {q['options'][k]}",
                key=f"mock_rad_{qid}",
                label_visibility="collapsed",
            )
            if picked is not None:
                selections[qid] = picked
            st.divider()

        if st.button("📨 Nộp bài & Xem giải thích chi tiết", type="primary", use_container_width=True):
            score = 0
            now = datetime.now().isoformat(timespec="seconds")
            for q in mock_qs:
                qid = q["id"]
                sel = selections.get(qid)
                if sel is not None:
                    is_corr = sel == q["correct"]
                    if is_corr:
                        score += 1
                    prev_att = progress["answers"].get(qid, {}).get("attempts", 0)
                    progress["answers"][qid] = {
                        "selected": sel,
                        "is_correct": is_corr,
                        "attempts": prev_att + 1,
                        "timestamp": now,
                    }
            pct = (score / len(mock_qs) * 100) if mock_qs else 0.0
            progress["mock_history"].append(
                {
                    "timestamp": now.replace("T", " "),
                    "score": score,
                    "total": len(mock_qs),
                    "pct": pct,
                    "filter_desc": mock_state["filter_desc"],
                }
            )
            persist_progress(progress, all_qs, push_gist=True)
            mock_state["submitted"] = True
            mock_state["score"] = score
            st.rerun()
    else:
        score = mock_state.get("score", 0)
        total = len(mock_qs)
        pct = (score / total * 100) if total else 0.0
        st.success(f"🎉 **Kết quả: {score} / {total} câu đúng ({pct:.1f}%)**")
        only_wrong = st.checkbox("Chỉ hiển thị câu sai / bỏ trống", value=False)
        for i, q in enumerate(mock_qs, 1):
            qid = q["id"]
            sel = selections.get(qid)
            if only_wrong and sel == q["correct"]:
                continue
            render_question_card(q, i, total)
            render_explanation_panel(q, sel)
            st.divider()


# ---------------------------------------------------------------------------
# Mode 4: Study Guide HK261 (Video + 5 Slide PDFs)
# ---------------------------------------------------------------------------
def render_study_mode() -> None:
    content = load_study_guide()
    if not content.strip():
        st.error(f"Không tìm thấy tài liệu ôn tập tại `{STUDY_GUIDE_PATH}`.")
        return

    top1, top2 = st.columns([2.6, 1.4])
    with top1:
        st.markdown("## 📚 Tài Liệu Ôn Tập Trọng Tâm HK261")
    with top2:
        st.download_button(
            "⬇ Tải file ôn tập (.md)",
            data=content.encode("utf-8"),
            file_name="on_tap_261.md",
            mime="text/markdown",
            use_container_width=True,
        )

    # Split markdown into top-level sections by '## '
    parts = content.split("\n## ")
    intro = parts[0].strip()
    sections: list[tuple[str, str]] = []
    for raw in parts[1:]:
        lines = raw.splitlines()
        title = lines[0].strip()
        body = "## " + raw
        sections.append((title, body))

    options = ["📄 Xem toàn bộ tài liệu"] + [t for t, _ in sections]
    picked = st.selectbox("Chuyển nhanh tới chương / mục:", options, key="study_section_pick")

    if picked == "📄 Xem toàn bộ tài liệu":
        st.markdown(content)
    else:
        for title, body in sections:
            if title == picked:
                st.caption(intro.splitlines()[-1] if intro else "")
                st.markdown(body)
                break


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------
def main() -> None:
    st.set_page_config(
        page_title="Quiz Pháp luật Đại cương",
        page_icon="⚖️",
        layout="wide",
        initial_sidebar_state="auto",
    )
    inject_css()

    all_qs = load_questions()
    exams = load_exams()
    if not all_qs:
        st.error(f"Không tìm thấy dữ liệu câu hỏi tại `{QUESTIONS_PATH}`.")
        return

    if "progress" not in st.session_state:
        st.session_state["progress"] = init_progress(all_qs)
    progress = st.session_state["progress"]

    # Always keep current token synced for localStorage bridge
    st.session_state["_current_token"] = (
        ps.encode_state(progress, all_qs)
        if (progress.get("answers") or progress.get("bookmarks"))
        else ""
    )

    # Top mode switcher (accessible directly on iPhone without opening sidebar)
    active_mode = st.session_state.get("top_mode", MODE_EXAMS)
    cols = st.columns(4)
    for col, m in zip(cols, ALL_MODES):
        if col.button(
            m,
            key=f"mode_btn_{m}",
            type="primary" if active_mode == m else "secondary",
            use_container_width=True,
        ):
            st.session_state["top_mode"] = m
            st.rerun()

    filtered = render_sidebar(all_qs, progress, active_mode)

    if active_mode == MODE_EXAMS:
        render_exams_mode(all_qs, exams, progress)
    elif active_mode == MODE_STUDY:
        render_study_mode()
    elif active_mode == MODE_PRACTICE:
        render_practice_mode(all_qs, filtered, progress)
    else:
        render_mock_mode(all_qs, progress)

    # Inject anti-pull-to-refresh + localStorage bridge (single 0-height iframe)
    inject_browser_bridge()


if __name__ == "__main__":
    main()
