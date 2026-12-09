"""Dashboard numbers computed from a user's stored activity (no hardcoded values).

Rules (simple and explainable):
- XP: +10 per correct exam answer, +5 per completed (not terminated) exam,
  +5 per study summary viewed, +2 per answered doubt.
- Level: 1 + XP // 500. The next level needs level * 500 XP.
- Streak: consecutive days (India time) with any activity, counted back from
  today; if nothing yet today, counting starts from yesterday.
- Topic accuracy: correct answers / questions served, over submitted exams.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
XP_PER_LEVEL = 500
LEVEL_TITLES = [
    (1, "Budget Beginner"),
    (2, "Speech Reader"),
    (3, "Scheme Tracker"),
    (5, "Policy Analyst"),
    (8, "Fiscal Analyst"),
    (12, "Budget Expert"),
]


def _ist_date(iso: Optional[str]) -> Optional[date]:
    if not iso:
        return None
    return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone(IST).date()


def level_title(level: int) -> str:
    title = LEVEL_TITLES[0][1]
    for min_level, name in LEVEL_TITLES:
        if level >= min_level:
            title = name
    return title


def streak_days(active_days: set[date], today: date) -> int:
    day = today if today in active_days else today - timedelta(days=1)
    count = 0
    while day in active_days:
        count += 1
        day -= timedelta(days=1)
    return count


def _bar_classes(accuracy: int) -> tuple[str, str]:
    if accuracy >= 80:
        return "bg-deep-forest-green", "text-deep-forest-green"
    if accuracy >= 65:
        return "bg-soft-sage", "text-deep-forest-green"
    if accuracy >= 50:
        return "bg-muted-copper", "text-copper-deep"
    return "bg-light-error", "text-light-error"


def _num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def build_dashboard(activity: dict, profile: Optional[dict] = None, now: Optional[datetime] = None) -> dict:
    now = (now or datetime.now(IST)).astimezone(IST)
    attempts = activity.get("attempts", [])
    studies = activity.get("studies", [])
    doubts = activity.get("doubts", [])

    # Topic accuracy from submitted exams
    answer_by_key = {(a["attempt_id"], a["question_id"]): a["option_index"] for a in activity.get("answers", [])}
    per_topic: dict[str, list[int]] = defaultdict(lambda: [0, 0])  # [correct, total]
    correct_total = 0
    for q in activity.get("questions", []):
        chosen = answer_by_key.get((q["attempt_id"], q["question_id"]))
        ok = chosen is not None and chosen == q["correct_index"]
        per_topic[q["topic"]][1] += 1
        if ok:
            per_topic[q["topic"]][0] += 1
            correct_total += 1
    strengths = []
    for topic, (c, t) in per_topic.items():
        acc = round(100 * c / t) if t else 0
        bar, text = _bar_classes(acc)
        strengths.append({"topic": topic, "accuracy": acc, "answered": t, "barClass": bar, "textClass": text})
    strengths.sort(key=lambda s: (-s["accuracy"], s["topic"]))

    completed = [a for a in attempts if a.get("status") == "completed"]
    ok_studies = [s for s in studies if s.get("status") == "ok"]
    ok_doubts = [d for d in doubts if d.get("status") == "ok"]
    xp = 10 * correct_total + 5 * len(completed) + 5 * len(ok_studies) + 2 * len(ok_doubts)
    level = 1 + xp // XP_PER_LEVEL

    active_days = {
        d
        for d in (
            [_ist_date(a.get("submitted_at")) for a in attempts]
            + [_ist_date(s.get("created_at")) for s in studies]
            + [_ist_date(d.get("created_at")) for d in doubts]
        )
        if d is not None
    }

    history = []
    for a in attempts:
        if not a.get("submitted_at"):
            continue
        terminated = a.get("status") == "terminated"
        history.append(
            {
                "id": a["id"],
                "date": _ist_date(a["submitted_at"]).strftime("%d %b %Y"),
                "label": f"{', '.join(a.get('speeches') or [])} · {', '.join(a.get('topics') or [])} "
                f"({a.get('question_count', 0)} MCQs)",
                "score": f"{_num(a.get('base_marks')):.2f} + {_num(a.get('time_bonus')):.2f} = {_num(a.get('total_score')):.2f}",
                "status": "Ended: left exam window" if terminated else "Completed",
                "terminated": terminated,
            }
        )
        if len(history) >= 10:
            break

    today = now.date()
    week = []
    for back in range(6, -1, -1):
        d = today - timedelta(days=back)
        week.append({"label": d.strftime("%a")[0], "date": d.isoformat(), "active": d in active_days, "today": back == 0})

    # Last 6 submitted exams, oldest first, for the performance chart
    trend = []
    for a in reversed([a for a in attempts if a.get("submitted_at")][:6]):
        trend.append(
            {
                "id": a["id"],
                "date": _ist_date(a["submitted_at"]).strftime("%d %b"),
                "accuracy": int(a.get("accuracy_pct") or 0),
                "timeBonus": round(_num(a.get("time_bonus")), 2),
                "questions": a.get("question_count", 0),
            }
        )

    answered_total = sum(t for _, t in per_topic.values())
    last = next((st for st in studies if st.get("status") == "ok"), None)
    last_study = (
        {"budgetYear": last.get("budget_year"), "speechType": last.get("speech_type"), "topic": last.get("topic"),
         "date": _ist_date(last.get("created_at")).strftime("%d %b %Y")}
        if last and last.get("topic")
        else None
    )

    return {
        "name": (profile or {}).get("full_name"),
        "overallAccuracy": round(100 * correct_total / answered_total) if answered_total else None,
        "lastStudy": last_study,
        "week": week,
        "trend": trend,
        "examTarget": (profile or {}).get("exam_target"),
        "streakDays": streak_days(active_days, now.date()),
        "level": level,
        "levelTitle": level_title(level),
        "xp": xp,
        "xpTarget": level * XP_PER_LEVEL,
        "strengths": strengths,
        "history": history,
        "totals": {
            "examsCompleted": len(completed),
            "examsTerminated": sum(1 for a in attempts if a.get("status") == "terminated"),
            "studySessions": len(ok_studies),
            "doubtsAnswered": len(ok_doubts),
            "correctAnswers": correct_total,
        },
    }
