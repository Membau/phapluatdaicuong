import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import progress_store as ps


def main() -> None:
    all_qs = json.loads((ROOT / "data" / "questions.json").read_text(encoding="utf-8"))
    total = len(all_qs)
    assert total >= 600, f"Unexpectedly few questions: {total}"

    # Case 1: Empty progress
    empty = ps.default_progress()
    tok0 = ps.encode_state(empty, all_qs)
    dec0 = ps.decode_state(tok0, all_qs)
    assert dec0 is not None
    assert len(dec0["answers"]) == 0
    assert len(dec0["bookmarks"]) == 0
    print(f"[OK] Empty token len={len(tok0)}")

    # Case 2: 40 answers + 5 bookmarks + resume pos
    p40 = ps.default_progress()
    for q in all_qs[:40]:
        sel = q["correct"]
        p40["answers"][q["id"]] = {
            "selected": sel,
            "is_correct": True,
            "attempts": 1,
            "timestamp": "2026-12-22T20:00:00",
        }
    p40["bookmarks"] = [q["id"] for q in all_qs[:5]]
    p40["last_exam"] = 3
    p40["last_idx"] = 17
    tok40 = ps.encode_state(p40, all_qs)
    dec40 = ps.decode_state(tok40, all_qs)
    assert dec40 is not None
    assert len(dec40["answers"]) == 40
    assert all(dec40["answers"][q["id"]]["selected"] == q["correct"] for q in all_qs[:40])
    assert set(dec40["bookmarks"]) == set(p40["bookmarks"])
    assert dec40["last_exam"] == 3 and dec40["last_idx"] == 17
    print(f"[OK] 40-answer token len={len(tok40)}")

    # Case 3: 350 answers
    p350 = ps.default_progress()
    for i, q in enumerate(all_qs[:350]):
        opts = list(q["options"].keys())
        sel = opts[i % len(opts)]
        p350["answers"][q["id"]] = {
            "selected": sel,
            "is_correct": sel == q["correct"],
            "attempts": 1,
            "timestamp": "2026-12-22T20:00:00",
        }
    tok350 = ps.encode_state(p350, all_qs)
    dec350 = ps.decode_state(tok350, all_qs)
    assert dec350 is not None and len(dec350["answers"]) == 350
    print(f"[OK] 350-answer token len={len(tok350)}")

    # Case 4: All answers + 100 bookmarks (worst case URL size)
    pall = ps.default_progress()
    for i, q in enumerate(all_qs):
        opts = list(q["options"].keys())
        sel = opts[(i * 7) % len(opts)]
        pall["answers"][q["id"]] = {
            "selected": sel,
            "is_correct": sel == q["correct"],
            "attempts": 1,
            "timestamp": "2026-12-22T20:00:00",
        }
    pall["bookmarks"] = [q["id"] for q in all_qs[::6]][:100]
    tok_all = ps.encode_state(pall, all_qs)
    dec_all = ps.decode_state(tok_all, all_qs)
    assert dec_all is not None
    assert len(dec_all["answers"]) == total
    assert len(dec_all["bookmarks"]) == 100
    assert all(
        dec_all["answers"][q["id"]]["selected"] == pall["answers"][q["id"]]["selected"]
        for q in all_qs
    )
    assert len(tok_all) < 700, f"Token too long: {len(tok_all)}"
    print(f"[OK] Full {total}-answer + 100-bookmark token len={len(tok_all)} (<700)")

    # Case 5: Corrupted tokens
    for bad in ["", None, "garbage", "v2.abc.def", "v1.!!!.???", "v1.abc"]:
        assert ps.decode_state(bad, all_qs) is None
    print("[OK] Corrupted tokens safely return None")

    # Case 6: Merge progress
    merged = ps.merge_progress(p40, dec_all)
    assert len(merged["answers"]) == total
    assert len(merged["bookmarks"]) >= 100
    print("[OK] Merge progress passed")


if __name__ == "__main__":
    main()
