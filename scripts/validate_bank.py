import json
import re
import sys
from pathlib import Path

ROOT = Path(r"d:\Hoc_Tap\261\pldc\quiz")
RAW_PATH = ROOT / "data" / "raw_questions.json"
EXP_DIR = ROOT / "data" / "explanations"
OUT_PATH = ROOT / "data" / "questions.json"
MISSING_PATH = ROOT / "data" / "missing_ids.json"

MOJIBAKE_PATTERNS = [
    "\ufffd",
    "Ã¡",
    "Ã©",
    "Ã³",
    "Ãº",
    "á»",
    "áº",
    "Ä‘",
    "ðỀ",
    "ñúng",
]


def has_mojibake(s: str) -> bool:
    return any(p in s for p in MOJIBAKE_PATTERNS)


def main():
    raw_qs = json.loads(RAW_PATH.read_text(encoding="utf-8"))
    exp_map: dict[str, dict] = {}
    for f in sorted(EXP_DIR.glob("*.json")):
        try:
            items = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"[WARN] Failed reading {f.name}: {e}")
            continue
        for item in items:
            if isinstance(item, dict) and "id" in item:
                exp_map[item["id"]] = item

    merged = []
    errors = []
    missing_ids = []
    mojibake_hits = []

    for q in raw_qs:
        qid = q["id"]
        exp = exp_map.get(qid)
        if not exp:
            missing_ids.append(qid)
            errors.append(f"{qid}: missing explanation")
            continue

        opt_keys = list(q["options"].keys())
        corr = exp.get("correct", q["correct"])
        if corr not in opt_keys:
            errors.append(f"{qid}: invalid correct key {corr!r} (valid: {opt_keys})")
            missing_ids.append(qid)
            continue

        summary = (exp.get("summary") or "").strip()
        if not summary:
            errors.append(f"{qid}: empty explanation summary")
            missing_ids.append(qid)
            continue

        opts_exp = exp.get("options") or {}
        bad_opt = False
        for k in opt_keys:
            val = (opts_exp.get(k) or "").strip()
            if not val:
                errors.append(f"{qid}: empty explanation for option {k}")
                bad_opt = True
        if bad_opt:
            missing_ids.append(qid)
            continue

        # Mojibake check
        texts_to_check = [q["question"], summary, exp.get("note", "")]
        texts_to_check.extend(q["options"].values())
        texts_to_check.extend(opts_exp.get(k, "") for k in opt_keys)
        for t in texts_to_check:
            if has_mojibake(t):
                mojibake_hits.append(f"{qid}: {t[:80]!r}")
                break

        merged.append(
            {
                "id": qid,
                "source": q["source"],
                "sources": q.get("sources", [q["source"]]),
                "topic": exp.get("topic", "Luật Tố tụng & Khác"),
                "type": q["type"],
                "question": q["question"],
                "options": q["options"],
                "correct": corr,
                "correct_from_pdf": q["correct"] is not None,
                "explanation": {
                    "summary": summary,
                    "options": {k: opts_exp[k].strip() for k in opt_keys},
                },
                "note": (exp.get("note") or "").strip(),
            }
        )

    MISSING_PATH.write_text(json.dumps(sorted(set(missing_ids)), indent=2), encoding="utf-8")

    # Summary stats
    by_src: dict[str, int] = {}
    by_topic: dict[str, int] = {}
    for m in merged:
        by_src[m["source"]] = by_src.get(m["source"], 0) + 1
        by_topic[m["topic"]] = by_topic.get(m["topic"], 0) + 1

    print(f"Raw questions: {len(raw_qs)}")
    print(f"Valid merged:  {len(merged)}")
    print(f"Errors:        {len(errors)}")
    print(f"Mojibake hits: {len(mojibake_hits)}")

    if errors:
        print("\nSample errors:")
        for e in errors[:20]:
            print("  -", e)
    if mojibake_hits:
        print("\nSample mojibake hits:")
        for h in mojibake_hits[:10]:
            print("  -", h)

    if not errors:
        OUT_PATH.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n[OK] Wrote {len(merged)} validated questions to {OUT_PATH}")
        print("\nBy source:")
        for s, c in sorted(by_src.items()):
            print(f"  - {s}: {c}")
        print("\nBy topic:")
        for t, c in sorted(by_topic.items(), key=lambda x: -x[1]):
            print(f"  - {t}: {c}")
        if mojibake_hits:
            sys.exit(2)
        sys.exit(0)
    else:
        print(f"\n[FAIL] Missing/invalid IDs saved to {MISSING_PATH}")
        sys.exit(1)


if __name__ == "__main__":
    main()
