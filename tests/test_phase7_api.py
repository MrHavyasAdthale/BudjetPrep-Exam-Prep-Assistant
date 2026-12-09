"""Phase 7 API tests: FastAPI route handlers and exam lifecycle."""

import pytest
from fastapi import HTTPException

import main as api_main

TEST_USER = api_main.AuthUser(id="00000000-0000-0000-0000-000000000001", email="student@example.com")


def test_health_speeches_topics_source_and_dashboard():
    assert api_main.health()["status"] == "ok"

    years = api_main.list_speeches()["years"]
    assert any(y["year"] == "2026–27" and y["pending"] is True for y in years)

    topics = api_main.list_topics(year="2025-26", speech="Full")["topics"]
    assert len(topics) >= 5

    source = api_main.get_source(year="2025-26", speech="Full", para="22")
    assert "Kisan Credit Cards" in source["verbatimText"]

    dash = api_main.dashboard_summary(user=TEST_USER)
    assert "streakDays" in dash


def test_exam_lifecycle_setup_answer_submit_results(seeded_pool):
    with pytest.raises(HTTPException) as exc:
        api_main.exam_setup(api_main.ExamSetupRequest(rules_accepted=False, question_count=3), user=TEST_USER)
    assert exc.value.status_code == 422

    setup = api_main.exam_setup(
        api_main.ExamSetupRequest(
            speeches=["2025–26 Full"],
            topics=["Agriculture"],
            question_count=3,
            rules_accepted=True,
        ),
        user=TEST_USER,
    )
    attempt_id = setup["attempt_id"]
    questions = setup["questions"]
    assert len(questions) == 3
    assert all("correct_index" not in q and "explanation" not in q for q in questions)
    assert sum(q["allocatedSeconds"] for q in questions) == setup["total_seconds"]

    # Options are shuffled per attempt, so read this attempt's correct index server-side.
    correct = api_main._STORE_OVERRIDE.get_attempt(TEST_USER.id, attempt_id)["questions"][0]["correct_index"]
    saved = api_main.exam_save_answer(
        attempt_id,
        api_main.ExamAnswerRequest(question_id=questions[0]["id"], option_index=correct),
        user=TEST_USER,
    )
    assert saved["saved"] is True

    res = api_main.exam_submit(attempt_id, api_main.ExamSubmitRequest(terminated_reason=None), user=TEST_USER)
    assert float(res["baseMarks"]) == 1.0

    fetched = api_main.exam_results(attempt_id, user=TEST_USER)
    assert fetched["attempt_id"] == attempt_id


def test_study_refuses_off_topic_input():
    with pytest.raises(HTTPException) as exc:
        api_main.study_topic(
            api_main.StudyRequest(budget_year="2025-26", speech_type="Full", topic="Cryptocurrency"),
            user=TEST_USER,
        )
    assert exc.value.status_code == 422


def test_get_clients_caches_singleton_instances(monkeypatch):
    api_main._get_clients.cache_clear()
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", "test-supa-key")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")

    calls = {"supa": 0, "gemini": 0, "groq": 0}
    monkeypatch.setattr(api_main, "create_client", lambda u, k: (calls.__setitem__("supa", calls["supa"] + 1) or object()))
    monkeypatch.setattr(api_main.genai, "Client", lambda api_key: (calls.__setitem__("gemini", calls["gemini"] + 1) or object()))
    monkeypatch.setattr(api_main, "Groq", lambda api_key: (calls.__setitem__("groq", calls["groq"] + 1) or object()))

    first = api_main._get_clients()
    second = api_main._get_clients()
    assert first is second
    assert calls == {"supa": 1, "gemini": 1, "groq": 1}
    api_main._get_clients.cache_clear()


def test_exam_respects_question_count_and_varies_between_attempts(seeded_pool):
    def _start(n):
        return api_main.exam_setup(
            api_main.ExamSetupRequest(
                speeches=["2025–26 Full"], topics=["Agriculture"], question_count=n, rules_accepted=True
            ),
            user=TEST_USER,
        )

    first = _start(5)
    second = _start(5)
    assert len(first["questions"]) == 5 and len(second["questions"]) == 5
    ids1 = {q["id"] for q in first["questions"]}
    ids2 = {q["id"] for q in second["questions"]}
    # Least-served questions are preferred, so a 12-question pool gives two disjoint sets of 5.
    assert ids1.isdisjoint(ids2)

    ten = _start(10)
    assert len(ten["questions"]) == 10
    assert len({q["id"] for q in ten["questions"]}) == 10


def test_exam_reports_shortfall_instead_of_inventing_questions(seeded_pool):
    res = api_main.exam_setup(
        api_main.ExamSetupRequest(
            speeches=["2025–26 Full"], topics=["Agriculture"], question_count=20, rules_accepted=True
        ),
        user=TEST_USER,
    )
    assert len(res["questions"]) == 12
    assert res["notice"] and "12 of 20" in res["notice"]


def test_exam_with_empty_pool_and_no_generation_is_an_error(monkeypatch):
    monkeypatch.setattr(api_main, "QUESTION_POOL", {})
    monkeypatch.setattr(api_main, "_grow_pool", lambda *a, **k: (0, 1, None))
    with pytest.raises(HTTPException) as exc:
        api_main.exam_setup(
            api_main.ExamSetupRequest(
                speeches=["2025–26 Full"], topics=["Agriculture"], question_count=5, rules_accepted=True
            ),
            user=TEST_USER,
        )
    assert exc.value.status_code == 503


def test_topics_lists_full_catalog_when_counts_unavailable(monkeypatch):
    monkeypatch.setattr(api_main, "_topic_evidence_counts", lambda y, s: None)
    res = api_main.list_topics(year="2025-26", speech="Full")
    names = [t["name"] for t in res["topics"]]
    assert len(names) == 14
    assert "Health" in names and "Banking & Financial Sector" in names
    assert res["counts_checked"] is False
    assert all(t["paraCount"] is None for t in res["topics"])


def test_topics_marks_low_evidence_topics_unavailable(monkeypatch):
    from topics import all_topic_names

    counts = {n: 6 for n in all_topic_names()}
    counts["Housing & Urban Development"] = 1
    monkeypatch.setattr(api_main, "_topic_evidence_counts", lambda y, s: counts)
    res = api_main.list_topics(year="2025-26", speech="Full")
    housing = next(t for t in res["topics"] if t["name"] == "Housing & Urban Development")
    assert housing["available"] is False
    assert res["topics"][-1]["name"] == "Housing & Urban Development"


# --- Generation-path tests (retrieval + Groq mocked; guardrails run for real) ---

from types import SimpleNamespace

from generation import GeneratedStudySet, GenerationResult, MCQItem, SummaryPoint
from retrieval import RetrievalResult

_CHUNKS = [
    {
        "para_no": str(n),
        "page": 9,
        "budget_year": "2025-26",
        "speech_type": "Full",
        "official_url": "https://www.indiabudget.gov.in",
        "text": f"Scheme number {n} will cover {n * 10} districts and support {n} lakh farmers.",
    }
    for n in range(1, 9)
]


def _fake_retrieval(**kwargs):
    return RetrievalResult(
        status="ok", message="ok", budget_year="2025-26", speech_type="Full", topic=kwargs["topic"], chunks=_CHUNKS
    )


def _mcq_for(chunk):
    n = chunk["para_no"]
    return MCQItem(
        question=f"How many districts will scheme number {n} cover?",
        options=[f"{int(n) * 10} districts", "7 districts", "3 districts", "2 districts"],
        correct_index=0,
        explanation=f"The paragraph says scheme {n} covers {int(n) * 10} districts.",
        para_no=n,
        complexity="numerical",
    )


def _patch_live(monkeypatch, summary=True, mcqs_per_call=5):
    monkeypatch.setattr(api_main, "_get_clients", lambda: (object(), object(), object()))
    monkeypatch.setattr(api_main, "retrieve_for_topic", _fake_retrieval)

    def _gen(**kwargs):
        chunks = kwargs["chunks"]
        data = GeneratedStudySet(
            summary_points=[SummaryPoint(text=f"Scheme {c['para_no']} is announced.", para_no=c["para_no"]) for c in chunks[:3]]
            if summary and kwargs.get("include_summary", True)
            else [],
            mcqs=[_mcq_for(c) for c in chunks[:mcqs_per_call]],
        )
        return GenerationResult(status="ok", message="ok", data=data)

    monkeypatch.setattr(api_main, "generate_study_set", _gen)


def test_study_returns_summary_even_when_mcqs_are_insufficient(monkeypatch):
    monkeypatch.setattr(api_main, "QUESTION_POOL", {})
    _patch_live(monkeypatch, mcqs_per_call=2)
    res = api_main.study_topic(api_main.StudyRequest(budget_year="2025-26", speech_type="Full", topic="Agriculture"), user=TEST_USER)
    assert res["status"] == "ok"
    assert len(res["summary_points"]) == 3
    assert res["mcq_status"] == "insufficient_source_material"
    assert res["mcqs"] == []


def test_exam_generates_validated_questions_when_pool_is_empty(monkeypatch):
    monkeypatch.setattr(api_main, "QUESTION_POOL", {})
    monkeypatch.setattr(api_main, "SERVED_COUNT", {})
    _patch_live(monkeypatch)
    res = api_main.exam_setup(
        api_main.ExamSetupRequest(
            speeches=["2025–26 Full"], topics=["Agriculture"], question_count=5, rules_accepted=True
        ),
        user=TEST_USER,
    )
    assert len(res["questions"]) == 5
    attempt = api_main._STORE_OVERRIDE.get_attempt(TEST_USER.id, res["attempt_id"])
    for q in attempt["questions"]:
        # Each served question cites a retrieved paragraph and its correct option is in that paragraph
        para = next(c for c in _CHUNKS if c["para_no"] == q["para_no"])
        assert q["options"][q["correct_index"]].split()[0] in para["text"]
