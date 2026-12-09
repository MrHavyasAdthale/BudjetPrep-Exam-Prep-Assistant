"""Phase 8 tests: EC-SEC (security) and EC-VAL (validation) priority checklist + P7.2 integration."""

import re
from pathlib import Path

import pytest
from fastapi import HTTPException

import main as api_main

TEST_USER = api_main.AuthUser(id="00000000-0000-0000-0000-000000000001", email="student@example.com")
from generation import GeneratedStudySet, MCQItem, SummaryPoint
from guardrails import validate_study_set


# --- EC-SEC (Security) ---


def test_EC_SEC_01_no_secrets_in_frontend_bundle():
    dist_dir = Path("frontend/dist")
    assert dist_dir.exists(), "frontend/dist must be built before security scan"
    secret_patterns = ("SUPABASE_SERVICE_KEY", "GROQ_API_KEY", "GEMINI_API_KEY", "gsk_", "AIzaSy")
    for file in dist_dir.rglob("*"):
        if file.is_file() and file.suffix in (".js", ".html", ".css"):
            content = file.read_text(encoding="utf-8", errors="ignore")
            for pat in secret_patterns:
                assert pat not in content, f"Secret pattern {pat!r} found in {file}"


def test_EC_SEC_03_cors_allows_configured_origin_only():
    cors_mw = [m for m in api_main.app.user_middleware if "CORSMiddleware" in str(m.cls)]
    assert len(cors_mw) == 1
    origins = cors_mw[0].kwargs.get("allow_origins", [])
    assert "*" not in origins
    assert "http://localhost:5173" in origins


def test_EC_SEC_04_EC_EXS_07_exam_setup_never_leaks_answers(seeded_pool):
    setup = api_main.exam_setup(
        api_main.ExamSetupRequest(
            speeches=["2025–26 Full"],
            topics=["Agriculture"],
            question_count=5,
            rules_accepted=True,
        ),
        user=TEST_USER,
    )
    for q in setup["questions"]:
        assert "correct_index" not in q
        assert "explanation" not in q


def test_EC_SEC_06_error_responses_do_not_leak_internals():
    with pytest.raises(HTTPException) as exc:
        api_main.get_source(year="2025-26", speech="Full", para="999999")
    assert exc.value.status_code == 404
    detail = str(exc.value.detail)
    assert "Traceback" not in detail
    assert "SUPABASE" not in detail


# --- EC-VAL (Validation) ---


def _base_chunks():
    return [
        {
            "para_no": "22",
            "page": 9,
            "budget_year": "2025-26",
            "speech_type": "Full",
            "text": (
                "Kisan Credit Cards (KCC) facilitate short term loans for 7.7 crore farmers. "
                "The loan limit under the Modified Interest Subvention Scheme will be enhanced from ₹3 lakh to 5 lakh."
            ),
        },
        {
            "para_no": "45",
            "page": 15,
            "budget_year": "2025-26",
            "speech_type": "Full",
            "text": "An outlay of ₹1,50,000 crore is proposed with 5 per cent interest subvention.",
        },
    ]


def test_EC_VAL_01_EC_VAL_02_unretrieved_and_cross_speech_rejected():
    gen = GeneratedStudySet(
        summary_points=[SummaryPoint(text="KCC limit is ₹5 lakh.", para_no="22")],
        mcqs=[
            MCQItem(
                question="What is the KCC limit?",
                options=["₹2 lakh", "₹3 lakh", "₹5 lakh", "₹6 lakh"],
                correct_index=2,
                explanation="₹5 lakh.",
                para_no="999",
                complexity="recall",
            )
        ],
    )
    res = validate_study_set(gen, _base_chunks(), "2025-26", "Full", required_mcqs=1)
    assert res.status == "insufficient_source_material"
    assert any("not in retrieved set" in r for r in res.rejected_reasons)


def test_EC_VAL_03_answer_not_in_paragraph_rejected():
    gen = GeneratedStudySet(
        summary_points=[SummaryPoint(text="KCC limit is ₹5 lakh.", para_no="22")],
        mcqs=[
            MCQItem(
                question="What is the KCC limit?",
                options=["₹2 lakh", "₹3 lakh", "₹5 lakh", "₹9 lakh"],
                correct_index=3,
                explanation="₹5 lakh.",
                para_no="22",
                complexity="numerical",
            )
        ],
    )
    res = validate_study_set(gen, _base_chunks(), "2025-26", "Full", required_mcqs=1)
    assert res.status == "insufficient_source_material"
    assert any("not found in cited para" in r for r in res.rejected_reasons)


def test_EC_VAL_06_EC_VAL_13_indian_grouping_percent_and_metadata_exemptions():
    gen = GeneratedStudySet(
        summary_points=[SummaryPoint(text="Outlay is ₹1,50,000 crore in 2025-26.", para_no="45")],
        mcqs=[
            MCQItem(
                question="In 2025-26 (Para 45), what outlay is proposed?",
                options=["₹1,00,000 crore", "₹1,50,000 crore", "₹2,00,000 crore", "₹50,000 crore"],
                correct_index=1,
                explanation="Para 45 specifies ₹1,50,000 crore with 5% interest subvention.",
                para_no="45",
                complexity="numerical",
            )
        ],
    )
    res = validate_study_set(gen, _base_chunks(), "2025-26", "Full", required_mcqs=1)
    assert res.status == "ok"
    assert "numbers_in_paragraph" in res.mcqs[0].checks_passed


def test_EC_VAL_07_EC_VAL_08_EC_VAL_09_EC_VAL_10_EC_VAL_15_rejected_and_never_padded():
    bad = [
        # EC-VAL-07: Negative stem
        MCQItem(
            question="Which is NOT in KCC?",
            options=["7.7 crore farmers", "₹5 lakh", "KCC", "Solar"],
            correct_index=3,
            explanation="Solar",
            para_no="22",
            complexity="recall",
        ),
        # EC-VAL-08: All of the above
        MCQItem(
            question="Who benefits from KCC?",
            options=["Farmers", "Fishermen", "Dairy", "All of the above"],
            correct_index=3,
            explanation="7.7 crore farmers",
            para_no="22",
            complexity="recall",
        ),
        # EC-VAL-09: Duplicate options
        MCQItem(
            question="What is the KCC limit?",
            options=["₹5 lakh", "5 lakh", "₹3 lakh", "₹2 lakh"],
            correct_index=0,
            explanation="5 lakh",
            para_no="22",
            complexity="numerical",
        ),
        # EC-VAL-10: Wrong option count (3 options)
        MCQItem(
            question="What is the KCC limit?",
            options=["₹3 lakh", "₹5 lakh", "₹2 lakh"],
            correct_index=1,
            explanation="5 lakh",
            para_no="22",
            complexity="numerical",
        ),
    ]
    gen = GeneratedStudySet(
        summary_points=[SummaryPoint(text="KCC limit is ₹5 lakh.", para_no="22")],
        mcqs=bad,
    )
    res = validate_study_set(gen, _base_chunks(), "2025-26", "Full", required_mcqs=5)
    assert res.status == "insufficient_source_material"
    assert res.mcqs == []


# --- P7.2 Frontend-to-Backend Integration Contract ---


def test_P7_2_frontend_api_paths_exist_in_fastapi_routes():
    client_src = Path("frontend/src/api/client.js").read_text(encoding="utf-8")
    route_paths = {getattr(r, "path", "") for r in api_main.app.routes}

    expected_backend_paths = [
        "/health",
        "/speeches",
        "/topics",
        "/study",
        "/source",
        "/timeline",
        "/exam/setup",
        "/exam/{attempt_id}/answer",
        "/exam/{attempt_id}/submit",
        "/exam/{attempt_id}/results",
        "/dashboard",
    ]
    for path in expected_backend_paths:
        assert path in route_paths, f"Missing FastAPI route: {path}"

    # Verify client.js calls each static prefix
    for prefix in ("/health", "/speeches", "/topics", "/study", "/source", "/timeline", "/exam/setup", "/dashboard"):
        assert prefix in client_src, f"frontend/src/api/client.js missing {prefix}"
    assert re.search(r"/exam/\$\{encodeURIComponent\(attemptId\)\}/(answer|submit|results)", client_src)
