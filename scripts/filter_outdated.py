"""Remove genuinely outdated legal questions from data/questions.json.

Saves removed records to data/removed_outdated.json for local audit.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUESTIONS_PATH = ROOT / "data" / "questions.json"
REMOVED_PATH = ROOT / "data" / "removed_outdated.json"

OUTDATED_IDS = {
    # Repealed/superseded laws (Hiến pháp 1992, Luật Quốc tịch 1998, Luật Tổ chức QH 2001, BLHS 1999, Luật DN 1999)
    "q_0004", "q_0009", "q_0025", "q_0026", "q_0027", "q_0029", "q_0031", "q_0038",
    "q_0039", "q_0041", "q_0063", "q_0068", "q_0086", "q_0087", "q_0106", "q_0111",
    "q_0125", "q_0197", "q_0203", "q_0215", "q_0233", "q_0274", "q_0288", "q_0306",
    "q_0334", "q_0340", "q_0358", "q_0359", "q_0364", "q_0366", "q_0368", "q_0410",
    "q_0669", "q_0671", "q_0672", "q_0673", "q_0675",
    # Outdated administrative divisions, Government ministries/agencies & NA term (pre-2025 reorganization & Huế)
    "q_0003", "q_0006", "q_0020", "q_0030", "q_0032", "q_0037", "q_0105", "q_0107",
    "q_0108", "q_0119", "q_0123", "q_0132", "q_0192", "q_0205", "q_0209", "q_0267",
    "q_0272", "q_0353",
    # Superseded legal rules (Bộ trưởng QĐ/Chỉ thị, VKS khởi tố dân sự, pháp nhân BLHS 1999, HĐLĐ mùa vụ, thời hiệu 10 năm BLDS 2005)
    "q_0163", "q_0479", "q_0621", "q_0665", "q_0687", "q_0702",
}


def main() -> None:
    questions = json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))
    existing_ids = {q["id"] for q in questions}
    missing = sorted(OUTDATED_IDS - existing_ids)
    assert not missing, f"Missing expected IDs in questions.json: {missing}"

    kept = [q for q in questions if q["id"] not in OUTDATED_IDS]
    removed = [q for q in questions if q["id"] in OUTDATED_IDS]

    assert len(removed) == len(OUTDATED_IDS) == 61, f"Expected 61 removed, got {len(removed)}"
    assert len(kept) + len(removed) == len(questions)

    QUESTIONS_PATH.write_text(json.dumps(kept, ensure_ascii=False, indent=2), encoding="utf-8")
    REMOVED_PATH.write_text(json.dumps(removed, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[OK] Removed {len(removed)} outdated questions -> {REMOVED_PATH}")
    print(f"[OK] Kept {len(kept)} current questions -> {QUESTIONS_PATH}")


if __name__ == "__main__":
    main()
