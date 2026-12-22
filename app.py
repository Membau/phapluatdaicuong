import json
import os
import random
from datetime import datetime
from pathlib import Path

import streamlit as st

# ---------------------------------------------------------------------------
# Paths & Constants
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
QUESTIONS_PATH = DATA_DIR / "questions.json"
PROGRESS_PATH = DATA_DIR / "progress.json"

STATUS_OPTIONS = [
    "Tất cả",
    "Chưa làm",
    "Làm sai",
    "Đã đánh dấu ⭐",
    "Đã làm đúng",
]


# ---------------------------------------------------------------------------
# Persistence Helpers (atomic JSON writes)
# ---------------------------------------------------------------------------
def default_progress() -> dict:
    return {
        "answers": {},      # qid -> {selected, is_correct, attempts, timestamp}
        "bookmarks": [],    # list of qid
        "last_qid": None,
        "mock_history": [], # list of {timestamp, score, total, pct, filter_desc}
    }


def load_progress() -> dict:
    if not PROGRESS_PATH.exists():
        return default_progress()
    try:
        data = json.loads(PROGRESS_PATH.read_text(encoding="utf-8"))
        base = default_progress()
        base.update(data if isinstance(data, dict) else {})
        if not isinstance(base.get("answers"), dict):
            base["answers"] = {}
        if not isinstance(base.get("bookmarks"), list):
            base["bookmarks"] = []
        if not isinstance(base.get("mock_history"), list):
            base["mock_history"] = []
        return base
    except Exception:
        return default_progress()


def save_progress(progress: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp_path = PROGRESS_PATH.with_suffix(".json.tmp")
    tmp_path.write_text(
        json.dumps(progress, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    os.replace(tmp_path, PROGRESS_PATH)


@st.cache_data(show_spinner=False)
def load_questions() -> list[dict]:
    if not QUESTIONS_PATH.exists():
        return []
    return json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Styling (Zero external CDN, clean readable Vietnamese cards)
# ---------------------------------------------------------------------------
def inject_css() -> None:
    st.markdown(
        """
        <style>
        .block-container {
            padding-top: 1.5rem;
            padding-bottom: 3rem;
            max-width: 980px;
        }
        .q-card {
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 14px;
            padding: 1.25rem 1.4rem;
            margin-bottom: 1rem;
            box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
        }
        .q-badges {
            display: flex;
            flex-wrap: wrap;
            gap: 0.45rem;
            margin-bottom: 0.7rem;
            align-items: center;
        }
        .badge {
            display: inline-block;
            padding: 0.2rem 0.6rem;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 600;
            line-height: 1.3;
        }
        .badge-num { background: #dbeafe; color: #1e40af; }
        .badge-src { background: #f1f5f9; color: #334155; }
        .badge-topic { background: #ede9fe; color: #5b21b6; }
        .badge-tf { background: #fef3c7; color: #92400e; }
        .q-text {
            font-size: 1.08rem;
            font-weight: 600;
            color: #0f172a;
            line-height: 1.6;
            margin: 0;
        }
        .exp-box {
            border-radius: 12px;
            padding: 0.9rem 1.1rem;
            margin: 0.5rem 0;
            border-left: 5px solid #94a3b8;
            background: #f8fafc;
            color: #1e293b;
            line-height: 1.55;
        }
        .exp-correct {
            background: #ecfdf5;
            border-left-color: #10b981;
            border: 1px solid #a7f3d0;
            border-left-width: 5px;
        }
        .exp-wrong-picked {
            background: #fef2f2;
            border-left-color: #ef4444;
            border: 1px solid #fecaca;
            border-left-width: 5px;
        }
        .exp-wrong-other {
            background: #fffbeb;
            border-left-color: #f59e0b;
            border: 1px solid #fde68a;
            border-left-width: 5px;
        }
        .exp-title {
            font-weight: 700;
            margin-bottom: 0.25rem;
            font-size: 0.96rem;
        }
        .exp-reason {
            font-size: 0.93rem;
            color: #334155;
        }
        .summary-box {
            background: #eff6ff;
            border: 1px solid #bfdbfe;
            border-left: 5px solid #2563eb;
            border-radius: 10px;
            padding: 0.85rem 1.05rem;
            margin: 0.65rem 0;
            color: #1e3a8a;
            line-height: 1.55;
        }
        .note-box {
            background: #fff7ed;
            border: 1px solid #fed7aa;
            border-left: 5px solid #ea580c;
            border-radius: 10px;
            padding: 0.7rem 1rem;
            margin: 0.5rem 0;
            color: #9a3412;
            font-size: 0.9rem;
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
        </style>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# UI Components
# ---------------------------------------------------------------------------
def escape_html(text: str) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def render_question_card(q: dict, display_idx: int, total: int) -> None:
    type_badge = (
        '<span class="badge badge-tf">Đúng / Sai</span>'
        if q.get("type") == "true_false"
        else ""
    )
    src_label = escape_html(q.get("source", ""))
    if len(q.get("sources", [])) > 1:
        src_label += f" (+{len(q['sources']) - 1} nguồn)"
    st.markdown(
        f"""
        <div class="q-card">
            <div class="q-badges">
                <span class="badge badge-num">Câu {display_idx}/{total} · {escape_html(q['id'])}</span>
                <span class="badge badge-src">📄 {src_label}</span>
                <span class="badge badge-topic">📚 {escape_html(q.get('topic', 'Khác'))}</span>
                {type_badge}
            </div>
            <p class="q-text">{escape_html(q['question'])}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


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
            f"""
            <div class="summary-box">
                <strong>💡 Kiến thức trọng tâm:</strong> {escape_html(summary)}
            </div>
            """,
            unsafe_allow_html=True,
        )

    if note:
        st.markdown(
            f"""
            <div class="note-box">
                <strong>⚠️ Lưu ý pháp lý / nguồn đề:</strong> {escape_html(note)}
            </div>
            """,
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
            f"""
            <div class="{css_cls}">
                <div class="exp-title">{tag} · {escape_html(key)}. {escape_html(opt_text)}</div>
                <div class="exp-reason">{escape_html(reason)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_question_grid(
    filtered_qs: list[dict],
    current_idx: int,
    answers: dict,
    bookmarks: set[str],
    key_prefix: str = "grid",
) -> int | None:
    st.markdown(
        """
        <div style="font-size:0.82rem; color:#475569; margin-bottom:0.5rem;">
            <span class="legend-dot" style="background:#2563eb;"></span>Đang xem &nbsp;
            <span class="legend-dot" style="background:#16a34a;"></span>Đúng &nbsp;
            <span class="legend-dot" style="background:#dc2626;"></span>Sai &nbsp;
            <span class="legend-dot" style="background:#cbd5e1;"></span>Chưa làm &nbsp;
            ⭐ Đã đánh dấu
        </div>
        """,
        unsafe_allow_html=True,
    )
    cols_per_row = 10
    # Paginate grid if very large so UI stays snappy
    page_size = 100
    total = len(filtered_qs)
    total_pages = max(1, (total + page_size - 1) // page_size)
    default_page = current_idx // page_size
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
            q = filtered_qs[idx]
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
                key=f"{key_prefix}_btn_{qid}",
                use_container_width=True,
                type="primary" if idx == current_idx else "secondary",
            ):
                clicked_idx = idx
    return clicked_idx


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
def render_sidebar(all_qs: list[dict], progress: dict) -> tuple[str, list[dict]]:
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
        st.caption("Tự động lưu tiến trình vào `data/progress.json`")

        c1, c2 = st.columns(2)
        c1.metric("Đã làm", f"{answered_all}/{total_all}")
        c2.metric("Tỷ lệ đúng", f"{acc:.1f}%")
        c3, c4 = st.columns(2)
        c3.metric("Đúng ✅", correct_all)
        c4.metric("Sai ❌", wrong_all)
        st.progress(answered_all / total_all if total_all else 0.0)
        st.caption(f"⭐ Đã đánh dấu: **{len(bookmarks)}** câu")

        st.divider()
        mode = st.radio(
            "Chế độ học",
            ["Luyện tập", "Thi thử"],
            index=0,
            key="app_mode",
        )

        filtered = all_qs
        if mode == "Luyện tập":
            st.subheader("🔎 Bộ lọc câu hỏi")
            sources = ["Tất cả"] + sorted({q["source"] for q in all_qs})
            topics = ["Tất cả"] + sorted({q.get("topic", "Khác") for q in all_qs})

            sel_source = st.selectbox("Bộ đề", sources, key="flt_source")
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
                    q
                    for q in filtered
                    if q["id"] in answers and not answers[q["id"]].get("is_correct")
                ]
            elif sel_status == "Đã đánh dấu ⭐":
                filtered = [q for q in filtered if q["id"] in bookmarks]
            elif sel_status == "Đã làm đúng":
                filtered = [
                    q
                    for q in filtered
                    if q["id"] in answers and answers[q["id"]].get("is_correct")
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
        with st.expander("💾 Sao lưu / Khôi phục tiến trình"):
            st.download_button(
                "⬇ Tải progress.json",
                data=json.dumps(progress, ensure_ascii=False, indent=2),
                file_name=f"pldc_progress_{datetime.now().strftime('%Y%m%d_%H%M')}.json",
                mime="application/json",
                use_container_width=True,
            )
            uploaded = st.file_uploader(
                "⬆ Khôi phục từ file JSON",
                type=["json"],
                key="upload_progress",
            )
            if uploaded is not None and st.button("Áp dụng file đã tải", use_container_width=True):
                try:
                    loaded = json.loads(uploaded.getvalue().decode("utf-8"))
                    if isinstance(loaded, dict) and isinstance(loaded.get("answers"), dict):
                        base = default_progress()
                        base.update(loaded)
                        st.session_state["progress"] = base
                        save_progress(base)
                        st.success("Đã khôi phục tiến trình!")
                        st.rerun()
                    else:
                        st.error("File JSON không đúng định dạng.")
                except Exception as e:
                    st.error(f"Lỗi đọc file: {e}")

        with st.expander("🗑️ Đặt lại tiến trình"):
            st.warning("Thao tác này sẽ xóa toàn bộ câu đã làm và đánh dấu.")
            confirm = st.checkbox("Tôi chắc chắn muốn xóa toàn bộ tiến trình", key="confirm_reset")
            if st.button("Xóa tiến trình", disabled=not confirm, use_container_width=True):
                fresh = default_progress()
                st.session_state["progress"] = fresh
                st.session_state["practice_idx"] = 0
                st.session_state["retry_ids"] = set()
                save_progress(fresh)
                st.rerun()

    return mode, filtered


# ---------------------------------------------------------------------------
# Practice Mode
# ---------------------------------------------------------------------------
def render_practice_mode(filtered: list[dict], progress: dict) -> None:
    st.markdown("## 📖 Luyện tập Pháp luật Đại cương")
    if not filtered:
        st.info("Không có câu hỏi nào khớp với bộ lọc hiện tại. MemBau thử đổi bộ lọc bên trái nhé!")
        return

    # Track filter signature so index resets cleanly when filters change
    flt_sig = (
        st.session_state.get("flt_source", "Tất cả"),
        st.session_state.get("flt_topic", "Tất cả"),
        st.session_state.get("flt_status", "Tất cả"),
        st.session_state.get("flt_kw", "").strip().lower(),
    )
    if st.session_state.get("last_flt_sig") != flt_sig:
        st.session_state["last_flt_sig"] = flt_sig
        # Resume at last_qid if present in filtered list
        last_qid = progress.get("last_qid")
        id_to_idx = {q["id"]: i for i, q in enumerate(filtered)}
        st.session_state["practice_idx"] = id_to_idx.get(last_qid, 0)

    idx = int(st.session_state.get("practice_idx", 0))
    idx = max(0, min(idx, len(filtered) - 1))
    st.session_state["practice_idx"] = idx

    q = filtered[idx]
    qid = q["id"]
    answers = progress["answers"]
    bookmarks = set(progress["bookmarks"])
    retry_ids: set[str] = st.session_state.setdefault("retry_ids", set())

    # Persist last viewed question
    if progress.get("last_qid") != qid:
        progress["last_qid"] = qid
        save_progress(progress)

    # Top bar: bookmark + jump
    top_c1, top_c2, top_c3 = st.columns([2, 2, 1.4])
    with top_c1:
        jump = st.number_input(
            "Nhảy đến câu",
            min_value=1,
            max_value=len(filtered),
            value=idx + 1,
            step=1,
            label_visibility="collapsed",
            key=f"jump_input_{len(filtered)}",
        )
        if jump - 1 != idx:
            st.session_state["practice_idx"] = int(jump - 1)
            st.rerun()
    with top_c2:
        st.caption(f"Đang xem câu **{idx + 1} / {len(filtered)}**")
    with top_c3:
        is_bm = qid in bookmarks
        if st.button(
            "★ Bỏ đánh dấu" if is_bm else "☆ Đánh dấu",
            key=f"bm_{qid}",
            use_container_width=True,
        ):
            if is_bm:
                progress["bookmarks"] = [b for b in progress["bookmarks"] if b != qid]
            else:
                progress["bookmarks"].append(qid)
            save_progress(progress)
            st.rerun()

    render_question_card(q, idx + 1, len(filtered))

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
    )

    nav1, nav2, nav3, nav4 = st.columns([1.2, 1.8, 1.3, 1.2])
    with nav1:
        if st.button("⬅ Câu trước", disabled=idx == 0, use_container_width=True):
            st.session_state["practice_idx"] = idx - 1
            st.rerun()
    with nav2:
        if not is_locked:
            if st.button(
                "✅ Kiểm tra đáp án",
                type="primary",
                disabled=choice is None,
                use_container_width=True,
            ):
                is_corr = choice == q["correct"]
                prev_attempts = ans_record.get("attempts", 0) if ans_record else 0
                progress["answers"][qid] = {
                    "selected": choice,
                    "is_correct": is_corr,
                    "attempts": prev_attempts + 1,
                    "timestamp": datetime.now().isoformat(timespec="seconds"),
                }
                retry_ids.discard(qid)
                save_progress(progress)
                st.rerun()
        else:
            if st.button("🔄 Làm lại câu này", use_container_width=True):
                retry_ids.add(qid)
                st.rerun()
    with nav3:
        # Next unanswered question shortcut
        next_un = next(
            (i for i in range(idx + 1, len(filtered)) if filtered[i]["id"] not in answers),
            None,
        )
        if next_un is None:
            next_un = next(
                (i for i in range(0, idx) if filtered[i]["id"] not in answers),
                None,
            )
        if st.button(
            "⏭ Câu chưa làm",
            disabled=next_un is None,
            use_container_width=True,
        ):
            st.session_state["practice_idx"] = next_un
            st.rerun()
    with nav4:
        if st.button("Câu tiếp ➡", disabled=idx >= len(filtered) - 1, use_container_width=True):
            st.session_state["practice_idx"] = idx + 1
            st.rerun()

    if is_locked and ans_record is not None:
        st.divider()
        render_explanation_panel(q, ans_record.get("selected"))

    st.divider()
    with st.expander("🗂️ Danh sách & trạng thái các câu hỏi", expanded=False):
        clicked = render_question_grid(filtered, idx, answers, bookmarks, key_prefix="prac_grid")
        if clicked is not None:
            st.session_state["practice_idx"] = clicked
            st.rerun()


# ---------------------------------------------------------------------------
# Mock Exam Mode
# ---------------------------------------------------------------------------
def render_mock_mode(all_qs: list[dict], progress: dict) -> None:
    st.markdown("## 🎯 Thi thử (Mock Exam)")
    mock_state = st.session_state.get("mock_exam")

    if not mock_state:
        st.write("Chọn số lượng câu hỏi và phạm vi để tạo đề thi thử ngẫu nhiên:")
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
        if st.button(
            "🚀 Bắt đầu làm bài",
            type="primary",
            disabled=len(pool) == 0,
        ):
            picked = random.sample(pool, min(n_q, len(pool)))
            st.session_state["mock_exam"] = {
                "ids": [q["id"] for q in picked],
                "selections": {},
                "submitted": False,
                "filter_desc": f"{sel_src} | {sel_top}",
                "started_at": datetime.now().isoformat(timespec="seconds"),
            }
            st.rerun()

        if progress.get("mock_history"):
            st.divider()
            st.subheader("📈 Lịch sử thi thử gần đây")
            for h in reversed(progress["mock_history"][-10:]):
                st.write(
                    f"- **{h['timestamp']}** — Điểm: **{h['score']}/{h['total']}** ({h['pct']:.1f}%) · {h.get('filter_desc', '')}"
                )
        return

    q_map = {q["id"]: q for q in all_qs}
    mock_qs = [q_map[qid] for qid in mock_state["ids"] if qid in q_map]
    selections: dict[str, str] = mock_state["selections"]

    top_l, top_r = st.columns([3, 1])
    with top_l:
        done_cnt = len(selections)
        st.caption(
            f"Đã chọn: **{done_cnt}/{len(mock_qs)}** câu · Phạm vi: {mock_state['filter_desc']}"
        )
    with top_r:
        if st.button("🆕 Tạo đề khác", use_container_width=True):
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
            save_progress(progress)
            mock_state["submitted"] = True
            mock_state["score"] = score
            st.rerun()
    else:
        score = mock_state.get("score", 0)
        total = len(mock_qs)
        pct = (score / total * 100) if total else 0.0
        st.success(f"🎉 **Kết quả bài thi thử: {score} / {total} câu đúng ({pct:.1f}%)**")

        only_wrong = st.checkbox("Chỉ hiển thị câu làm sai / bỏ trống", value=False)
        for i, q in enumerate(mock_qs, 1):
            qid = q["id"]
            sel = selections.get(qid)
            is_corr = sel == q["correct"]
            if only_wrong and is_corr:
                continue
            render_question_card(q, i, total)
            render_explanation_panel(q, sel)
            st.divider()


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------
def main() -> None:
    st.set_page_config(
        page_title="Quiz Pháp luật Đại cương",
        page_icon="⚖️",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_css()

    all_qs = load_questions()
    if not all_qs:
        st.error(
            f"Không tìm thấy dữ liệu câu hỏi tại `{QUESTIONS_PATH}`. Hãy chạy script tạo dữ liệu trước."
        )
        return

    if "progress" not in st.session_state:
        st.session_state["progress"] = load_progress()
    progress = st.session_state["progress"]

    mode, filtered = render_sidebar(all_qs, progress)
    if mode == "Luyện tập":
        render_practice_mode(filtered, progress)
    else:
        render_mock_mode(all_qs, progress)


if __name__ == "__main__":
    main()
