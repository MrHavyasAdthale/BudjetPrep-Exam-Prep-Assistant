"""Per-user persistence: study history, doubts, exam attempts, answers and results.

SupabaseUserStore writes to the tables created by sql/003_user_data.sql using the
backend's service key. Every method takes the *verified* user id from the login
token and filters by it, so one user can never read or change another's rows.

MemoryUserStore has the same interface and is used by the tests.

The exam "attempt" passed around in main.py is a plain dict:
    attempt_id, speeches, topics, requested_count, started_at (epoch seconds),
    total_seconds, questions (list of question dicts incl. correct_index),
    allocations (seconds per question), answers {question_id: {option_index, answered_at}},
    submitted_at, terminated_reason, result
"""

from __future__ import annotations

import copy
from datetime import datetime, timezone
from typing import Any, Optional, Protocol


def to_iso(ts: Optional[float]) -> Optional[str]:
    return None if ts is None else datetime.fromtimestamp(ts, timezone.utc).isoformat()


def from_iso(value: Optional[str]) -> Optional[float]:
    if not value:
        return None
    return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()


class UserStore(Protocol):
    def get_profile(self, user_id: str) -> Optional[dict]: ...
    def record_study(self, user_id: str, row: dict) -> None: ...
    def record_doubt(self, user_id: str, row: dict) -> None: ...
    def create_attempt(self, user_id: str, attempt: dict) -> None: ...
    def get_attempt(self, user_id: str, attempt_id: str) -> Optional[dict]: ...
    def save_answer(self, user_id: str, attempt_id: str, question_id: str, option_index: int, answered_at: float) -> None: ...
    def finish_attempt(self, user_id: str, attempt: dict) -> None: ...
    def activity(self, user_id: str) -> dict: ...


def _result_columns(attempt: dict) -> dict:
    r = attempt["result"] or {}
    stats = attempt.get("stats", {})
    return {
        "submitted_at": to_iso(attempt["submitted_at"]),
        "status": "terminated" if attempt.get("terminated_reason") else "completed",
        "terminated_reason": attempt.get("terminated_reason"),
        "correct_count": stats.get("correct"),
        "wrong_count": stats.get("wrong"),
        "unanswered_count": stats.get("unanswered"),
        "base_marks": float(r.get("baseMarks", 0) or 0),
        "time_bonus": float(str(r.get("timeBonus", "0")).lstrip("+") or 0),
        "total_score": float(r.get("totalScore", 0) or 0),
        "max_score": float(r.get("maxScore", 0) or 0),
        "accuracy_pct": stats.get("accuracy_pct"),
        "result": r,
    }


class SupabaseUserStore:
    def __init__(self, supabase: Any):
        self.sb = supabase

    # -- profile
    def get_profile(self, user_id: str) -> Optional[dict]:
        rows = (
            self.sb.table("profiles").select("full_name, exam_target").eq("id", user_id).limit(1).execute().data
            or []
        )
        return rows[0] if rows else None

    # -- study / doubts
    def record_study(self, user_id: str, row: dict) -> None:
        self.sb.table("study_sessions").insert({**row, "user_id": user_id}).execute()

    def record_doubt(self, user_id: str, row: dict) -> None:
        self.sb.table("doubt_questions").insert({**row, "user_id": user_id}).execute()

    # -- exams
    def create_attempt(self, user_id: str, attempt: dict) -> None:
        self.sb.table("exam_attempts").insert(
            {
                "id": attempt["attempt_id"],
                "user_id": user_id,
                "speeches": attempt["speeches"],
                "topics": attempt["topics"],
                "requested_count": attempt["requested_count"],
                "question_count": len(attempt["questions"]),
                "total_seconds": attempt["total_seconds"],
                "started_at": to_iso(attempt["started_at"]),
                "status": "in_progress",
            }
        ).execute()
        self.sb.table("exam_questions").insert(
            [
                {
                    "attempt_id": attempt["attempt_id"],
                    "position": i,
                    "question_id": q["id"],
                    "user_id": user_id,
                    "speech": q["speech"],
                    "topic": q["topic"],
                    "complexity": q["complexity"],
                    "para_no": str(q["para_no"]),
                    "page": q.get("page"),
                    "question": q["question"],
                    "options": q["options"],
                    "correct_index": q["correct_index"],
                    "explanation": q["explanation"],
                    "allocated_seconds": alloc,
                }
                for i, (q, alloc) in enumerate(zip(attempt["questions"], attempt["allocations"]))
            ]
        ).execute()

    def get_attempt(self, user_id: str, attempt_id: str) -> Optional[dict]:
        rows = (
            self.sb.table("exam_attempts").select("*").eq("id", attempt_id).eq("user_id", user_id).limit(1).execute().data
            or []
        )
        if not rows:
            return None
        a = rows[0]
        qs = (
            self.sb.table("exam_questions").select("*").eq("attempt_id", attempt_id).eq("user_id", user_id)
            .order("position").execute().data
            or []
        )
        ans = (
            self.sb.table("exam_answers").select("question_id, option_index, answered_at")
            .eq("attempt_id", attempt_id).eq("user_id", user_id).execute().data
            or []
        )
        return {
            "attempt_id": a["id"],
            "speeches": a["speeches"],
            "topics": a["topics"],
            "requested_count": a["requested_count"],
            "started_at": from_iso(a["started_at"]),
            "total_seconds": a["total_seconds"],
            "questions": [
                {
                    "id": q["question_id"],
                    "speech": q["speech"],
                    "topic": q["topic"],
                    "complexity": q["complexity"],
                    "para_no": q["para_no"],
                    "page": q["page"],
                    "question": q["question"],
                    "options": q["options"],
                    "correct_index": q["correct_index"],
                    "explanation": q["explanation"],
                }
                for q in qs
            ],
            "allocations": [q["allocated_seconds"] for q in qs],
            "answers": {
                r["question_id"]: {"option_index": r["option_index"], "answered_at": from_iso(r["answered_at"])}
                for r in ans
            },
            "submitted_at": from_iso(a.get("submitted_at")),
            "terminated_reason": a.get("terminated_reason"),
            "result": a.get("result"),
        }

    def save_answer(self, user_id: str, attempt_id: str, question_id: str, option_index: int, answered_at: float) -> None:
        self.sb.table("exam_answers").upsert(
            {
                "attempt_id": attempt_id,
                "question_id": question_id,
                "user_id": user_id,
                "option_index": option_index,
                "answered_at": to_iso(answered_at),
            },
            on_conflict="attempt_id,question_id",
        ).execute()

    def finish_attempt(self, user_id: str, attempt: dict) -> None:
        self.sb.table("exam_attempts").update(_result_columns(attempt)).eq("id", attempt["attempt_id"]).eq(
            "user_id", user_id
        ).execute()

    # -- dashboard inputs
    def activity(self, user_id: str) -> dict:
        attempts = (
            self.sb.table("exam_attempts")
            .select("id, speeches, topics, question_count, started_at, submitted_at, status, correct_count, "
                    "base_marks, time_bonus, total_score, accuracy_pct")
            .eq("user_id", user_id).order("started_at", desc=True).limit(200).execute().data
            or []
        )
        submitted_ids = [a["id"] for a in attempts if a.get("submitted_at")]
        questions: list[dict] = []
        answers: list[dict] = []
        if submitted_ids:
            questions = (
                self.sb.table("exam_questions").select("attempt_id, question_id, topic, correct_index")
                .eq("user_id", user_id).in_("attempt_id", submitted_ids).limit(5000).execute().data
                or []
            )
            answers = (
                self.sb.table("exam_answers").select("attempt_id, question_id, option_index")
                .eq("user_id", user_id).in_("attempt_id", submitted_ids).limit(5000).execute().data
                or []
            )
        studies = (
            self.sb.table("study_sessions").select("created_at, status, budget_year, speech_type, topic").eq("user_id", user_id)
            .order("created_at", desc=True).limit(1000).execute().data
            or []
        )
        doubts = (
            self.sb.table("doubt_questions").select("created_at, status").eq("user_id", user_id)
            .order("created_at", desc=True).limit(1000).execute().data
            or []
        )
        return {"attempts": attempts, "questions": questions, "answers": answers, "studies": studies, "doubts": doubts}


class MemoryUserStore:
    """In-memory store with the same behaviour, for tests and local runs without Supabase."""

    def __init__(self) -> None:
        self.profiles: dict[str, dict] = {}
        self.studies: list[dict] = []
        self.doubts: list[dict] = []
        self.attempts: dict[str, dict] = {}  # attempt_id -> {"user_id", "attempt"}

    def get_profile(self, user_id: str) -> Optional[dict]:
        return self.profiles.get(user_id)

    def record_study(self, user_id: str, row: dict) -> None:
        self.studies.append({**row, "user_id": user_id, "created_at": datetime.now(timezone.utc).isoformat()})

    def record_doubt(self, user_id: str, row: dict) -> None:
        self.doubts.append({**row, "user_id": user_id, "created_at": datetime.now(timezone.utc).isoformat()})

    def create_attempt(self, user_id: str, attempt: dict) -> None:
        self.attempts[attempt["attempt_id"]] = {"user_id": user_id, "attempt": copy.deepcopy(attempt)}

    def get_attempt(self, user_id: str, attempt_id: str) -> Optional[dict]:
        row = self.attempts.get(attempt_id)
        if row is None or row["user_id"] != user_id:
            return None
        return copy.deepcopy(row["attempt"])

    def save_answer(self, user_id: str, attempt_id: str, question_id: str, option_index: int, answered_at: float) -> None:
        row = self.attempts.get(attempt_id)
        if row and row["user_id"] == user_id:
            row["attempt"]["answers"][question_id] = {"option_index": option_index, "answered_at": answered_at}

    def finish_attempt(self, user_id: str, attempt: dict) -> None:
        row = self.attempts.get(attempt["attempt_id"])
        if row and row["user_id"] == user_id:
            row["attempt"] = copy.deepcopy(attempt)

    def activity(self, user_id: str) -> dict:
        attempts, questions, answers = [], [], []
        for aid, row in self.attempts.items():
            if row["user_id"] != user_id:
                continue
            a = row["attempt"]
            cols = _result_columns(a) if a.get("submitted_at") else {"status": "in_progress", "submitted_at": None}
            attempts.append(
                {
                    "id": aid,
                    "speeches": a["speeches"],
                    "topics": a["topics"],
                    "question_count": len(a["questions"]),
                    "started_at": to_iso(a["started_at"]),
                    **{k: cols.get(k) for k in ("submitted_at", "status", "correct_count", "base_marks", "time_bonus", "total_score", "accuracy_pct")},
                }
            )
            if a.get("submitted_at"):
                for q in a["questions"]:
                    questions.append({"attempt_id": aid, "question_id": q["id"], "topic": q["topic"], "correct_index": q["correct_index"]})
                for qid, ans in a["answers"].items():
                    answers.append({"attempt_id": aid, "question_id": qid, "option_index": ans["option_index"]})
        attempts.sort(key=lambda x: x["started_at"], reverse=True)
        return {
            "attempts": attempts,
            "questions": questions,
            "answers": answers,
            "studies": sorted([s for s in self.studies if s["user_id"] == user_id], key=lambda r: r["created_at"], reverse=True),
            "doubts": [d for d in self.doubts if d["user_id"] == user_id],
        }
