import json
import os
import re
import unicodedata
from pathlib import Path
import pymupdf

ROOT = Path(r"d:\Hoc_Tap\261\pldc\quiz")
SRC_DIR = ROOT / "Trắc nghiệm cuối kì"
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


def is_red(color_int: int) -> bool:
    r = (color_int >> 16) & 255
    g = (color_int >> 8) & 255
    b = color_int & 255
    return r > 150 and g < 80 and b < 80


def clean_ws(text: str) -> str:
    text = text.replace("\xa0", " ").replace("\u200b", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\s*\n\s*", " ", text)
    return text.strip()


def normalize_for_dedup(text: str) -> str:
    t = text.lower()
    t = re.sub(r"^câu\s*\d+\s*[:.\-]?\s*", "", t)
    t = unicodedata.normalize("NFC", t)
    t = re.sub(r"[^\w\s]", "", t, flags=re.UNICODE)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def parse_700_pdf() -> list[dict]:
    pdf_path = SRC_DIR / "700 câu trắc nghiêm có đáp án.pdf"
    doc = pymupdf.open(pdf_path)

    # Collect stream of (text, is_red) chunks across all pages, skipping header on p1 and page numbers
    segments: list[tuple[str, bool]] = []
    for pno, page in enumerate(doc):
        page_h = page.rect.height
        d = page.get_text("dict")
        # Sort blocks by y0, x0 (single column)
        blocks = [b for b in d["blocks"] if b.get("type") == 0]
        blocks.sort(key=lambda b: (round(b["bbox"][1], 1), b["bbox"][0]))
        for b in blocks:
            for l in b.get("lines", []):
                line_text = "".join(s["text"] for s in l.get("spans", [])).strip()
                if not line_text:
                    continue
                # Skip footer page number lines
                if l["bbox"][1] > page_h - 65 and re.fullmatch(r"\d{1,3}", line_text):
                    continue
                if "BACHKHOACNCP" in line_text.upper() or "TÀI LIỆU SƯU TẬP" in line_text.upper():
                    continue
                if pno == 0 and (
                    line_text.startswith("CÂU HỎI ÔN TẬP")
                    or line_text == "PHÁP LUẬT ĐẠI CƯƠNG"
                ):
                    continue
                for s in l.get("spans", []):
                    txt = s["text"]
                    if not txt:
                        continue
                    segments.append((txt, is_red(s["color"])))
                segments.append(("\n", False))

    # Build full string + per-character red mask
    full_chars: list[str] = []
    red_flags: list[bool] = []
    for txt, red in segments:
        for ch in txt:
            full_chars.append(ch)
            red_flags.append(red and not ch.isspace())
    full_text = "".join(full_chars)

    # Find question starts: "Câu <num>." or "Câu <num>:"
    q_pattern = re.compile(r"(?:^|\n)\s*Câu\s+(\d+)\s*[.:]\s*", re.MULTILINE)
    matches = list(q_pattern.finditer(full_text))
    print(f"[700 PDF] Found {len(matches)} question headers")

    items: list[dict] = []
    issues: list[str] = []
    opt_pattern = re.compile(r"(?:(?<=^)|(?<=[\s\n]))([ABCD])\s*[.,]\s+(?=\S)", re.MULTILINE)

    for idx, m in enumerate(matches):
        qnum = int(m.group(1))
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(full_text)
        chunk = full_text[start:end]
        chunk_red = red_flags[start:end]

        # Find all option markers (A., B., C., D.) in ANY order (handles A -> C -> B -> D column order!)
        marker_pat = re.compile(r"(?:^|[\n\s])([ABCD])\s*\.\s*", re.MULTILINE)
        raw_markers = []
        for om in marker_pat.finditer(chunk):
            lbl = om.group(1)
            m_str = om.group(0)
            lead_ws = len(m_str) - len(m_str.lstrip())
            lstart = om.start() + lead_ws
            cstart = om.end()
            # Filter out false matches inside prose like "A. B." or "Cả A." or "và B."
            prev_word = chunk[max(0, lstart - 10) : lstart].strip().lower()
            if prev_word.endswith(("cả", "và", "hoặc", "câu", "chọn", "như", "điều", "khoản", "điểm")):
                continue
            # Also skip if immediately preceded by comma or letter without newline
            if lstart > 0 and chunk[lstart - 1] in (",", "-", "/"):
                continue
            # Wait: allow duplicate C. -> D. typo only when label already seen and next is missing (handled below)
            raw_markers.append((lbl, lstart, cstart))

        # Keep first occurrence of A, B, C, D in appearance order;
        # handle known PDF label typos when exactly 4 markers exist (e.g. A,C,D,D or C,D,C,D or A,B,C,C)
        found_opts: list[tuple[str, int, int]] = []
        if len(raw_markers) == 4 and len({r[0] for r in raw_markers}) < 4:
            # Relabel sequentially A, B, C, D
            for (orig_lbl, lstart, cstart), new_lbl in zip(raw_markers, ["A", "B", "C", "D"]):
                found_opts.append((new_lbl, lstart, cstart))
        else:
            seen_labels: set[str] = set()
            for lbl, lstart, cstart in raw_markers:
                if lbl not in seen_labels:
                    found_opts.append((lbl, lstart, cstart))
                    seen_labels.add(lbl)
                elif len(found_opts) == 3 and "D" not in seen_labels:
                    found_opts.append(("D", lstart, cstart))
                    seen_labels.add("D")

        # Require at least 2 options; fix case where question text itself had an accidental marker before A
        if len(found_opts) < 2:
            issues.append(f"Q{qnum}: only {len(found_opts)} options found | raw={chunk[:120]!r}")
            continue

        q_text = clean_ws(chunk[: found_opts[0][1]])
        raw_options: dict[str, str] = {}
        opt_red_counts: dict[str, int] = {}
        opt_total_chars: dict[str, int] = {}
        opt_label_red: dict[str, bool] = {}

        for oi, (label, lstart, cstart) in enumerate(found_opts):
            cend = found_opts[oi + 1][1] if oi + 1 < len(found_opts) else len(chunk)
            raw_opt = chunk[cstart:cend]
            opt_val = clean_ws(raw_opt)
            raw_options[label] = opt_val
            l_red = any(chunk_red[lstart:cstart])
            c_red_list = [chunk_red[i] for i in range(cstart, cend) if not chunk[i].isspace()]
            opt_label_red[label] = l_red
            opt_red_counts[label] = sum(c_red_list)
            opt_total_chars[label] = len(c_red_list)

        # Sort options into canonical A, B, C, D order
        options: dict[str, str] = {k: raw_options[k] for k in ["A", "B", "C", "D"] if k in raw_options}

        # Determine correct answer from red color (only first ~25 questions have it)
        red_labels = [
            k
            for k in options
            if opt_label_red[k]
            or (opt_total_chars[k] > 0 and opt_red_counts[k] / opt_total_chars[k] >= 0.5)
        ]
        correct = None
        if len(red_labels) == 1:
            correct = red_labels[0]
        elif len(red_labels) > 1:
            correct = max(
                red_labels,
                key=lambda k: (opt_red_counts[k] / max(1, opt_total_chars[k]), opt_red_counts[k]),
            )
            issues.append(f"Q{qnum}: multiple red options {red_labels}, picked {correct}")

        if len(options) != 4:
            issues.append(f"Q{qnum}: {len(options)} options ({list(options.keys())}) | q={q_text[:60]!r}")

        items.append(
            {
                "source": "700 câu trắc nghiệm",
                "orig_num": qnum,
                "type": "mcq",
                "question": q_text,
                "options": options,
                "correct": correct,
            }
        )

    print(f"[700 PDF] Parsed {len(items)} questions | Issues: {len(issues)}")
    for iss in issues[:40]:
        print("  ISSUE:", iss)
    if len(issues) > 40:
        print(f"  ... ({len(issues) - 40} more issues)")
    # Save issues report
    (DATA_DIR / "parse_700_issues.txt").write_text("\n".join(issues), encoding="utf-8")
    return items


def parse_de_on_tap() -> list[dict]:
    q_doc = pymupdf.open(SRC_DIR / "@@ ĐỀ ÔN TẬP PHÁP LUẬT@@.pdf")
    a_doc = pymupdf.open(SRC_DIR / "Đáp án_ Tham khảo từ  nhiều nguồn.pdf")

    q_text = "\n".join(p.get_text("text") for p in q_doc)
    a_text = "\n".join(p.get_text("text") for p in a_doc)

    # Extract Phần I only (up to "II. PHẦN 2" or "PHẦN 2")
    p1_match = re.split(r"II\.\s*PHẦN\s*2", q_text, maxsplit=1)
    q_p1 = p1_match[0]

    q_matches = list(re.finditer(r"Câu\s+(\d+)\s*:\s*", q_p1))
    questions: dict[int, str] = {}
    for i, m in enumerate(q_matches):
        num = int(m.group(1))
        end = q_matches[i + 1].start() if i + 1 < len(q_matches) else len(q_p1)
        questions[num] = clean_ws(q_p1[m.end() : end])

    # Parse answers for 1..20
    a_p1 = re.split(r"Câu\s+21\s*:", a_text, maxsplit=1)[0]
    a_matches = list(re.finditer(r"Câu\s+(\d+)\s*:\s*", a_p1))
    answers: dict[int, tuple[str | None, str]] = {}
    for i, m in enumerate(a_matches):
        num = int(m.group(1))
        end = a_matches[i + 1].start() if i + 1 < len(a_matches) else len(a_p1)
        body = clean_ws(a_p1[m.end() : end])
        if body.lower().startswith("đúng"):
            corr = "A"
            hint = body[len("Đúng") :].lstrip(" :.->\n").strip()
        elif body.lower().startswith("sai"):
            corr = "B"
            hint = body[len("Sai") :].lstrip(" :.->\n").strip()
        else:
            corr = None
            hint = body
        answers[num] = (corr, hint)

    items: list[dict] = []
    for num in sorted(questions):
        corr, hint = answers.get(num, (None, ""))
        items.append(
            {
                "source": "Đề ôn tập Đúng/Sai",
                "orig_num": num,
                "type": "true_false",
                "question": questions[num],
                "options": {"A": "Đúng", "B": "Sai"},
                "correct": corr,
                "note_hint": hint,
            }
        )
    print(f"[Đề ôn tập] Parsed {len(items)} True/False questions")
    return items


def load_manual(filename: str) -> list[dict]:
    p = DATA_DIR / filename
    data = json.loads(p.read_text(encoding="utf-8"))
    print(f"[Manual {filename}] Loaded {len(data)} questions")
    return data


def main():
    all_raw = []
    all_raw.extend(parse_700_pdf())
    all_raw.extend(parse_de_on_tap())
    all_raw.extend(load_manual("manual_tong_hop.json"))
    all_raw.extend(load_manual("manual_de_cuoi_ki.json"))
    all_raw.extend(load_manual("manual_de_mau.json"))

    # Deduplicate by normalized question text (keep first with answer, merge sources)
    dedup_map: dict[str, dict] = {}
    unique_items: list[dict] = []
    dup_count = 0
    for item in all_raw:
        key = normalize_for_dedup(item["question"])
        # For short generic stems like "Chọn nhận định sai:", also include options
        if len(key) < 35:
            opts_sig = normalize_for_dedup(" ".join(item["options"].values()))
            key = f"{key}||{opts_sig}"
        if key in dedup_map:
            existing = dedup_map[key]
            if item["source"] not in existing["sources"]:
                existing["sources"].append(item["source"])
            if existing["correct"] is None and item["correct"] is not None:
                existing["correct"] = item["correct"]
            if item.get("note_hint") and not existing.get("note_hint"):
                existing["note_hint"] = item["note_hint"]
            dup_count += 1
        else:
            rec = {
                "id": "",
                "source": item["source"],
                "sources": [item["source"]],
                "type": item["type"],
                "question": item["question"],
                "options": item["options"],
                "correct": item["correct"],
                "note_hint": item.get("note_hint", ""),
            }
            dedup_map[key] = rec
            unique_items.append(rec)

    for i, rec in enumerate(unique_items, 1):
        rec["id"] = f"q_{i:04d}"

    out_path = DATA_DIR / "raw_questions.json"
    out_path.write_text(json.dumps(unique_items, ensure_ascii=False, indent=2), encoding="utf-8")

    # Summary
    by_src: dict[str, int] = {}
    no_correct = 0
    for r in unique_items:
        by_src[r["source"]] = by_src.get(r["source"], 0) + 1
        if r["correct"] is None:
            no_correct += 1
    print(f"\n=== SUMMARY ===")
    print(f"Total raw: {len(all_raw)} | Duplicates merged: {dup_count} | Unique: {len(unique_items)}")
    print(f"Without preset answer (correct=null): {no_correct}")
    for s, c in by_src.items():
        print(f"  - {s}: {c}")
    print(f"Saved to {out_path}")


if __name__ == "__main__":
    main()
