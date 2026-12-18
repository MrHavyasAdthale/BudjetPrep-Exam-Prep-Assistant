"""Per-user storage: login check, isolation between users, history recording and dashboard numbers."""

import re
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

import main as api_main
from generation import AnswerResult, AnswerSentence, GeneratedAnswer
from progress import IST, build_dashboard, streak_days
from user_store import SupabaseUserStore

ALICE = api_main.AuthUser(id="00000000-0000-0000-0000-00000000000a", email="alice@example.com")
BOB = api_main.AuthUser(id="00000000-0000-0000-0000-00000000000b", email="bob@example.com")


def _start(user, n=3):
    return api_main.exam_setup(
        api_main.ExamSetupRequest(speeches=["2025–26 Full"], topics=["Agriculture"], question_count=n, rules_accepted=True),
        user=user,
    )


# --- login token check ---


def test_missing_or_malformed_token_is_401():
    for header in (None, "", "Token abc"):
        with pytest.raises(HTTPException) as exc:
            api_main.current_user(authorization=header)
        assert exc.value.status_code == 401


def test_invalid_token_is_401_and_valid_token_is_cached(monkeypatch):
    api_main._AUTH_CACHE.clear()
    sb = MagicMock()
    monkeypatch.setattr(api_main, "_get_clients", lambda: (sb, object(), object()))

    sb.auth.get_user.side_effect = RuntimeError("invalid JWT")
    with pytest.raises(HTTPException) as exc:
        api_main.current_user(authorization="Bearer bad-token")
    assert exc.value.status_code == 401 and "sign in again" in exc.value.detail

    sb.auth.get_user.side_effect = None
    sb.auth.get_user.return_value = SimpleNamespace(user=SimpleNamespace(id=ALICE.id, email=ALICE.email))
    u1 = api_main.current_user(authorization="Bearer good-token")
    u2 = api_main.current_user(authorization="Bearer good-token")
    assert u1.id == ALICE.id == u2.id
    assert sb.auth.get_user.call_count == 2  # one failed call + one successful (second lookup cached)


def test_every_user_data_route_requires_login():
    protected = {
        "/study", "/ask", "/timeline", "/exam/setup", "/exam/{attempt_id}/answer",
        "/exam/{attempt_id}/submit", "/exam/{attempt_id}/results", "/dashboard", "/me",
    }
    for route in api_main.app.routes:
        if getattr(route, "path", None) in protected:
            deps = [d.call for d in route.dependant.dependencies]
            assert api_main.current_user in deps, route.path


# --- isolation between users ---


def test_other_users_cannot_see_or_change_an_attempt(seeded_pool):
    setup = _start(ALICE)
    aid = setup["attempt_id"]
    qid = setup["questions"][0]["id"]
    with pytest.raises(HTTPException) as exc:
        api_main.exam_save_answer(aid, api_main.ExamAnswerRequest(question_id=qid, option_index=0), user=BOB)
    assert exc.value.status_code == 404
    with pytest.raises(HTTPException):
        api_main.exam_submit(aid, api_main.ExamSubmitRequest(), user=BOB)
    with pytest.raises(HTTPException):
        api_main.exam_results(aid, user=BOB)
    # Bob's dashboard is empty
    assert api_main.dashboard_summary(user=BOB)["history"] == []


def test_exam_is_saved_and_dashboard_is_computed(seeded_pool, memory_user_store):
    setup = _start(ALICE, n=3)
    aid = setup["attempt_id"]
    stored = memory_user_store.get_attempt(ALICE.id, aid)
    q0 = stored["questions"][0]
    api_main.exam_save_answer(aid, api_main.ExamAnswerRequest(question_id=q0["id"], option_index=q0["correct_index"]), user=ALICE)
    result = api_main.exam_submit(aid, api_main.ExamSubmitRequest(), user=ALICE)
    assert result["countsSummary"] == "1 Correct · 0 Wrong · 2 Unanswered"
    # Results survive a reload from storage, and submitting twice returns the same result
    assert api_main.exam_results(aid, user=ALICE)["totalScore"] == result["totalScore"]
    assert api_main.exam_submit(aid, api_main.ExamSubmitRequest(), user=ALICE) == result

    dash = api_main.dashboard_summary(user=ALICE)
    assert dash["xp"] == 10 + 5  # one correct answer + one completed exam
    assert dash["level"] == 1 and dash["xpTarget"] == 500
    assert dash["streakDays"] == 1
    assert dash["strengths"][0]["topic"] == "Agriculture & Rural Development"
    assert dash["strengths"][0]["accuracy"] == 33
    assert len(dash["history"]) == 1 and dash["history"][0]["status"] == "Completed"
    assert dash["overallAccuracy"] == 33
    assert dash["trend"][0]["accuracy"] == 33
    assert dash["week"][-1]["today"] is True and dash["week"][-1]["active"] is True

    api_main._record("study", ALICE, {"budget_year": "2025-26", "speech_type": "Full", "topic": "Health",
                                      "status": "ok", "summary_points": 4, "mcqs": 5})
    dash = api_main.dashboard_summary(user=ALICE)
    assert dash["lastStudy"]["topic"] == "Health" and dash["xp"] == 20


def test_terminated_exam_is_recorded_as_terminated(seeded_pool):
    aid = _start(ALICE)["attempt_id"]
    api_main.exam_submit(aid, api_main.ExamSubmitRequest(terminated_reason="left_exam_window"), user=ALICE)
    dash = api_main.dashboard_summary(user=ALICE)
    assert dash["history"][0]["terminated"] is True
    assert dash["totals"]["examsTerminated"] == 1 and dash["totals"]["examsCompleted"] == 0


def test_study_and_doubt_are_recorded(monkeypatch, memory_user_store):
    from retrieval import RetrievalResult

    chunk = {"para_no": "22", "page": 9, "budget_year": "2025-26", "speech_type": "Full",
             "official_url": "u", "text": "The KCC loan limit will be enhanced to 5 lakh."}
    from test_agent import FakeGroq, _call, _resp

    groq = FakeGroq([
        _resp([_call("search_speech", {"speech_id": "2025-26_full", "query": "KCC limit"})]),
        _resp([_call("submit_answer", {"answerable": True, "sentences": [
            {"text": "The KCC limit goes to 5 lakh.", "speech_id": "2025-26_full", "para_no": "22"}]})]),
    ])
    monkeypatch.setattr(api_main, "_get_clients", lambda: (object(), object(), groq))
    monkeypatch.setattr(
        api_main, "retrieve_for_topic",
        lambda **k: RetrievalResult(status="ok", message="", budget_year="2025-26", speech_type="Full", topic=k["topic"], chunks=[chunk]),
    )
    api_main.ask_doubt(
        api_main.AskRequest(budget_year="2025-26", speech_type="Full", topic="Agriculture", question="What is the KCC limit?"),
        user=ALICE,
    )
    assert memory_user_store.doubts[0]["user_id"] == ALICE.id
    assert memory_user_store.doubts[0]["status"] == "ok"
    assert memory_user_store.doubts[0]["answer"][0]["para_no"] == "22"
    assert api_main.dashboard_summary(user=ALICE)["xp"] == 2


def test_history_logging_failure_does_not_break_the_answer(monkeypatch):
    class Broken:
        def record_study(self, *a):
            raise RuntimeError("db down")

    monkeypatch.setattr(api_main, "_STORE_OVERRIDE", Broken())
    api_main._record("study", ALICE, {"topic": "x"})  # logs, does not raise


# --- dashboard rules ---


def test_streak_counts_back_from_today_or_yesterday():
    today = date(2026, 12, 9)
    days = {date(2026, 12, 8), date(2026, 12, 7), date(2026, 12, 5)}
    assert streak_days(days, today) == 2
    assert streak_days(days | {today}, today) == 3
    assert streak_days({date(2026, 12, 1)}, today) == 0


def test_empty_dashboard_has_no_made_up_numbers():
    dash = build_dashboard({}, None, now=datetime(2026, 12, 9, 10, tzinfo=IST))
    assert dash["xp"] == 0 and dash["streakDays"] == 0 and dash["strengths"] == [] and dash["history"] == []


# --- Supabase store writes user_id on every row ---


def test_supabase_store_scopes_rows_to_the_user():
    sb = MagicMock()
    store = SupabaseUserStore(sb)
    attempt = {
        "attempt_id": "11111111-1111-1111-1111-111111111111", "speeches": ["2025–26 Full"], "topics": ["Agriculture"],
        "requested_count": 1, "started_at": 1_765_000_000.0, "total_seconds": 90,
        "questions": [{"id": "q1", "speech": "2025–26 Full", "topic": "Agriculture & Rural Development", "complexity": "recall",
                       "para_no": "22", "page": 9, "question": "Q?", "options": ["a", "b", "c", "d"],
                       "correct_index": 1, "explanation": "e"}],
        "allocations": [90],
    }
    store.create_attempt(ALICE.id, attempt)
    inserts = [c.args[0] for c in sb.table.return_value.insert.call_args_list]
    assert inserts[0]["user_id"] == ALICE.id
    assert all(row["user_id"] == ALICE.id for row in inserts[1])
    chain = sb.table.return_value.select.return_value.eq.return_value.eq.return_value
    chain.limit.return_value.execute.return_value.data = []
    assert store.get_attempt(ALICE.id, attempt["attempt_id"]) is None
    eq_calls = [c.args for c in sb.table.return_value.select.return_value.eq.return_value.eq.call_args_list]
    assert ("user_id", ALICE.id) in eq_calls


# --- migration: RLS on every table ---


def test_migration_enables_rls_on_every_user_table():
    sql = Path("backend/sql/003_user_data.sql").read_text(encoding="utf-8")
    tables = re.findall(r"create table if not exists public\.(\w+)", sql)
    assert set(tables) == {"profiles", "study_sessions", "doubt_questions", "exam_attempts", "exam_questions", "exam_answers"}
    for t in tables:
        assert f"alter table public.{t} enable row level security" in sql
        assert re.search(rf"create policy .* on public\.{t}\b", sql)
    # Correct answers are not readable before the attempt is submitted
    assert "a.submitted_at is not null" in sql
