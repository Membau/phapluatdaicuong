import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(r"d:\Hoc_Tap\261\pldc\quiz")
QUESTIONS_PATH = ROOT / "data" / "questions.json"
OUT_PATH = ROOT / "data" / "exams_40.json"

EXAM_SIZE = 40
SEED = 42


def main() -> None:
    questions = json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))
    all_ids = {q["id"] for q in questions}
    q_by_id = {q["id"]: q for q in questions}

    rng = random.Random(SEED)

    # Group by topic and shuffle inside each topic
    buckets: dict[str, list[dict]] = defaultdict(list)
    for q in questions:
        buckets[q.get("topic", "Khác")].append(q)
    for topic in sorted(buckets):
        rng.shuffle(buckets[topic])

    # Stratified round-robin distribution across all exam slots so every exam has balanced topics!
    num_exams = math.ceil(len(questions) / EXAM_SIZE)
    slots: list[list[dict]] = [[] for _ in range(num_exams)]
    topic_names = sorted(buckets.keys(), key=lambda t: -len(buckets[t]))
    cursor = 0
    for t in topic_names:
        for q in buckets[t]:
            # Place into next slot that isn't full (40)
            placed = False
            for _ in range(num_exams):
                s_idx = cursor % num_exams
                cursor += 1
                if len(slots[s_idx]) < EXAM_SIZE:
                    slots[s_idx].append(q)
                    placed = True
                    break
            assert placed

    # Supplement any slots under 40 (the last 12 needed to turn 708 -> 720) with high-yield final-exam questions
    high_yield_pool = [
        q for q in questions
        if "Đề thi cuối kì (tham khảo)" in q.get("sources", [q.get("source", "")])
    ]
    rng.shuffle(high_yield_pool)
    for s_idx, slot in enumerate(slots):
        need = EXAM_SIZE - len(slot)
        if need > 0:
            used_ids = {q["id"] for q in slot}
            candidates = [q for q in high_yield_pool if q["id"] not in used_ids]
            if len(candidates) < need:
                extras = [q for q in questions if q["id"] not in used_ids and q not in candidates]
                rng.shuffle(extras)
                candidates.extend(extras)
            slot.extend(candidates[:need])
        rng.shuffle(slot)

    exams = []
    for s_idx, slot in enumerate(slots):
        qids = [q["id"] for q in slot]
        tc = dict(Counter(q.get("topic", "Khác") for q in slot).most_common())
        # Count how many of these 40 are from the 708 base vs supplement
        exams.append(
            {
                "id": f"de_{s_idx + 1:02d}",
                "number": s_idx + 1,
                "title": f"Đề {s_idx + 1:02d}",
                "subtitle": f"40 câu · {len(tc)} chuyên đề",
                "question_ids": qids,
                "topic_counts": tc,
                "unique_count": len(set(qids)),
            }
        )

    # Strict validation assertions
    assert len(exams) == num_exams, f"Expected {num_exams} exams, got {len(exams)}"
    covered: set[str] = set()
    for ex in exams:
        qids = ex["question_ids"]
        assert len(qids) == 40, f"{ex['id']} has {len(qids)} questions"
        assert len(set(qids)) == 40, f"{ex['id']} has duplicate question IDs"
        for qid in qids:
            assert qid in q_by_id, f"Unknown ID {qid} in {ex['id']}"
        covered.update(qids)

    assert covered == all_ids, f"Missing {len(all_ids - covered)} question IDs"

    OUT_PATH.write_text(json.dumps(exams, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] Built {len(exams)} exams x {EXAM_SIZE} questions -> {OUT_PATH}")
    print(f"[OK] Total unique questions covered: {len(covered)}/{len(all_ids)}")
    for ex in exams:
        print(f"  - {ex['title']}: {len(ex['question_ids'])} câu | {len(ex['topic_counts'])} chủ đề")


if __name__ == "__main__":
    main()
