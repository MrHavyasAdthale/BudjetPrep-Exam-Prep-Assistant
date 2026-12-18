"""AI quota / rate-limit messages: each case is distinct, says when to retry, and reaches the API response."""

import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import main as api_main

TEST_USER = api_main.AuthUser(id="00000000-0000-0000-0000-000000000001", email="student@example.com")
from ai_errors import AIServiceError, budget_exhausted_error, classify_exception
from generation import AnswerResult, DailyTokenBudget, GenerationResult, generate_answer, generate_study_set
from retrieval import RetrievalResult

GROQ_TPD = (
    "Error code: 429 - {'error': {'message': 'Rate limit reached for model `openai/gpt-oss-20b` in organization "
    "org_x service tier on_demand on tokens per day (TPD): Limit 200000, Used 199800, Requested 1500. "
    "Please try again in 12m30.5s.', 'type': 'tokens', 'code': 'rate_limit_exceeded'}}"
)
GROQ_TPM = (
    "Error code: 429 - {'error': {'message': 'Rate limit reached for model `openai/gpt-oss-20b` on tokens per "
    "minute (TPM): Limit 8000, Used 7900, Requested 1500. Please try again in 9.2s.'}}"
)
GEMINI_DAY = "429 RESOURCE_EXHAUSTED. {'error': {'message': 'Quota exceeded for metric: embed_content requests per day'}}"
GEMINI_MIN = (
    "429 RESOURCE_EXHAUSTED. {'error': {'message': 'Quota exceeded ... requests per minute', "
    "'details': [{'retryDelay': '33s'}]}}"
)

CHUNK = {
    "para_no": "22",
    "page": 9,
    "budget_year": "2025-26",
    "speech_type": "Full",
    "official_url": "https://www.indiabudget.gov.in",
    "text": "The loan limit will be enhanced from ₹3 lakh to 5 lakh for loans taken through the KCC.",
}


# --- classification ---


def test_groq_daily_quota_is_quota_exhausted_with_wait():
    err = classify_exception(RuntimeError(GROQ_TPD), "groq")
    assert err.code == "quota_exhausted"
    assert err.retry_after_seconds == 751
    assert "daily quota" in err.message and "13 minutes" in err.message


def test_groq_per_minute_limit_is_rate_limited():
    err = classify_exception(RuntimeError(GROQ_TPM), "groq")
    assert err.code == "rate_limited"
    assert err.retry_after_seconds == 10
    assert "10 seconds" in err.message


def test_gemini_daily_and_per_minute_quota():
    day = classify_exception(RuntimeError(GEMINI_DAY), "gemini")
    assert day.code == "quota_exhausted" and "Gemini" in day.message
    minute = classify_exception(RuntimeError(GEMINI_MIN), "gemini")
    assert minute.code == "rate_limited" and minute.retry_after_seconds == 33


def test_unrelated_errors_are_not_classified():
    assert classify_exception(ValueError("bad input"), "gemini") is None


def test_own_budget_message_says_when_it_resets():
    err = budget_exhausted_error(datetime(2026, 12, 9, 22, 0, tzinfo=timezone.utc))
    assert err.code == "budget_exhausted"
    assert err.retry_after_seconds == 2 * 3600
    assert "midnight UTC" in err.message and "2 hours" in err.message
    assert err.http_status == 429


# --- generation layer keeps the specific error ---


def test_generation_reports_budget_and_quota_errors():
    exhausted = DailyTokenBudget(limit=10, used_tokens=10)
    res = generate_study_set(MagicMock(), "2025-26", "Full", "Agriculture", chunks=[CHUNK], budget=exhausted)
    assert res.status == "temporarily_unavailable" and res.error.code == "budget_exhausted"

    groq = MagicMock()
    groq.chat.completions.create.side_effect = RuntimeError(GROQ_TPD)
    res = generate_study_set(groq, "2025-26", "Full", "Agriculture", chunks=[CHUNK])
    assert res.error.code == "quota_exhausted"

    res = generate_answer(groq, "2025-26", "Full", "What is the KCC limit?", [CHUNK])
    assert res.status == "temporarily_unavailable" and res.error.code == "quota_exhausted"


# --- endpoints ---


def _clients(monkeypatch):
    monkeypatch.setattr(api_main, "_get_clients", lambda: (object(), object(), object()))


def _ok_retrieval(**kwargs):
    return RetrievalResult(
        status="ok", message="ok", budget_year="2025-26", speech_type="Full", topic=kwargs["topic"], chunks=[CHUNK]
    )


def test_study_raises_specific_error_and_handler_returns_429(monkeypatch):
    _clients(monkeypatch)
    monkeypatch.setattr(api_main, "retrieve_for_topic", _ok_retrieval)
    err = AIServiceError("rate_limited", "Wait about 9 seconds.", 9)
    monkeypatch.setattr(
        api_main, "generate_study_set", lambda **k: GenerationResult(status="temporarily_unavailable", message=err.message, error=err)
    )
    with pytest.raises(AIServiceError) as exc:
        api_main.study_topic(api_main.StudyRequest(budget_year="2025-26", speech_type="Full", topic="Agriculture"), user=TEST_USER)
    resp = api_main._ai_error_handler(None, exc.value)
    assert resp.status_code == 429
    assert resp.headers["retry-after"] == "9"
    assert json.loads(resp.body)["detail"] == {"code": "rate_limited", "message": "Wait about 9 seconds.", "retry_after_seconds": 9}


def _agent_groq(*script):
    from test_agent import FakeGroq

    return FakeGroq(list(script))


def test_gemini_quota_during_retrieval_becomes_ai_error(monkeypatch):
    from test_agent import _call, _resp

    groq = _agent_groq(_resp([_call("search_speech", {"speech_id": "2025-26_full", "query": "KCC limit"})]))
    monkeypatch.setattr(api_main, "_get_clients", lambda: (object(), object(), groq))

    def _boom(**kwargs):
        raise RuntimeError(GEMINI_DAY)

    monkeypatch.setattr(api_main, "retrieve_for_topic", _boom)
    with pytest.raises(AIServiceError) as exc:
        api_main.ask_doubt(
            api_main.AskRequest(budget_year="2025-26", speech_type="Full", topic="Agriculture", question="What is the KCC limit?"),
            user=TEST_USER,
        )
    assert exc.value.code == "quota_exhausted"


def test_ask_reports_budget_exhausted(monkeypatch):
    groq = _agent_groq()
    monkeypatch.setattr(api_main, "_get_clients", lambda: (object(), object(), groq))
    monkeypatch.setattr(api_main, "DAILY_BUDGET", DailyTokenBudget(limit=0))
    with pytest.raises(AIServiceError) as exc:
        api_main.ask_doubt(
            api_main.AskRequest(budget_year="2025-26", speech_type="Full", topic="Agriculture", question="What is the KCC limit?"),
            user=TEST_USER,
        )
    assert exc.value.code == "budget_exhausted"
    assert groq.requests == []  # no AI call once the daily budget is spent


def _exam(n):
    return api_main.exam_setup(
        api_main.ExamSetupRequest(speeches=["2025–26 Full"], topics=["Agriculture"], question_count=n, rules_accepted=True),
        user=TEST_USER,
    )


def test_exam_with_empty_pool_and_quota_error_raises_it(monkeypatch):
    monkeypatch.setattr(api_main, "QUESTION_POOL", {})
    quota = AIServiceError("quota_exhausted", "The free daily quota is used up.", 600)
    monkeypatch.setattr(api_main, "_grow_pool", lambda *a, **k: (0, 1, quota))
    with pytest.raises(AIServiceError) as exc:
        _exam(5)
    assert exc.value.code == "quota_exhausted"


def test_exam_partial_pool_explains_shortfall_with_quota_message(seeded_pool, monkeypatch):
    calls = []
    quota = AIServiceError("budget_exhausted", "BudgetPrep's daily AI limit has been used up.", 3600)

    def _grow(*a, **k):
        calls.append(1)
        return (0, 1, quota)

    monkeypatch.setattr(api_main, "_grow_pool", _grow)
    res = _exam(20)
    assert len(res["questions"]) == 12
    assert res["notice_code"] == "budget_exhausted"
    assert "12 of 20" in res["notice"] and "daily AI limit" in res["notice"]
    assert len(calls) == 1  # stops calling the AI after the first quota error


def test_timeline_stops_calling_ai_after_quota_and_reports_it(monkeypatch):
    import timeline

    groq = MagicMock()
    groq.chat.completions.create.side_effect = RuntimeError(GROQ_TPD)
    # Every speech "covers" the topic; the first Groq call hits the daily quota.
    monkeypatch.setattr(
        timeline,
        "retrieve_for_topic",
        lambda **k: RetrievalResult(
            status="ok", message="ok", budget_year=k["budget_year"], speech_type=k["speech_type"], topic=k["topic"],
            chunks=[dict(CHUNK, budget_year=k["budget_year"], speech_type=k["speech_type"])],
        ),
    )
    res = timeline.build_topic_timeline(
        supabase=MagicMock(), gemini_client=MagicMock(), groq_client=groq, topic="Agriculture",
        config=api_main.GEN_CONFIG, budget=None,
    )
    assert all(c.error_code == "quota_exhausted" for c in res.comparisons)
    assert groq.chat.completions.create.call_count == 1
