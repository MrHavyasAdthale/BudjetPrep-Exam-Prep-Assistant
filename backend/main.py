"""Phase 7: FastAPI entrypoint wiring retrieval, generation, guardrails, timeline, and exams."""

from __future__ import annotations

import json
import math
import os
import random
import time
import uuid
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, Optional

from dotenv import load_dotenv
import hashlib
import logging

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from google import genai
from groq import Groq
from pydantic import BaseModel, Field
from supabase import Client, create_client

from agent import AgentResult, parse_speech_id, run_agent, speech_id_of
from ai_errors import QUOTA_CODES, AIServiceError, classify_exception
from generation import DailyTokenBudget, GenerationConfig, generate_study_set
from guardrails import (
    ALLOWED_TOPICS_LOWER,
    AVAILABLE_YEARS,
    INTERIM_YEARS,
    PENDING_YEARS,
    normalize_for_match,
    validate_mcqs,
    validate_selection,
    validate_study_set,
)
from retrieval import DEFAULT_MIN_SIMILARITY, deduplicate_chunks, embed_query_cached, retrieve_for_topic
from timeline import TIMELINE_SPEECHES, build_topic_timeline
from progress import build_dashboard
from topics import TOPIC_CATALOG
from user_store import SupabaseUserStore, UserStore

logger = logging.getLogger("budgetprep")

load_dotenv(".env")
load_dotenv("backend/.env")

app = FastAPI(title="BudgetPrep API", version="0.2.0")

allowed_origins = [
    o.strip()
    for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",")
    if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.exception_handler(AIServiceError)
def _ai_error_handler(_request: Request, exc: AIServiceError) -> JSONResponse:
    """Quota / rate-limit / provider errors reach the UI as {detail: {code, message, retry_after_seconds}}."""
    headers = {"Retry-After": str(exc.retry_after_seconds)} if exc.retry_after_seconds else None
    return JSONResponse(status_code=exc.http_status, content={"detail": exc.to_detail()}, headers=headers)


def _retrieve(**kwargs: Any):
    """retrieve_for_topic, with Gemini embedding quota/rate errors turned into AIServiceError."""
    try:
        return retrieve_for_topic(**kwargs)
    except AIServiceError:
        raise
    except Exception as exc:
        err = classify_exception(exc, "gemini")
        if err is not None:
            raise err from exc
        raise


def _raise_generation_error(result: Any) -> None:
    """Turn a generation result that failed because of AI limits into an AIServiceError."""
    err = getattr(result, "error", None)
    if result.status == "temporarily_unavailable":
        raise err or AIServiceError("service_error", result.message, 60)


GEN_CONFIG = GenerationConfig.from_env()
DAILY_BUDGET = DailyTokenBudget(limit=GEN_CONFIG.daily_token_budget)
QUERY_EMBED_CACHE: dict[str, list[float]] = {}

# In-memory exam & question-bank stores (backed by Supabase in Phase 6A/6B)

# Validated MCQ pool, keyed by "year|speech_type|topic". Every entry was generated
# from retrieved paragraphs and passed guardrails.validate_mcqs, so each one cites
# a real paragraph. (In-memory: it is rebuilt after a Render restart/spin-down.)
QUESTION_POOL: dict[str, list[dict[str, Any]]] = {}
SERVED_COUNT: dict[str, int] = {}
TOPIC_AVAILABILITY_CACHE: dict[tuple[str, str], dict[str, int]] = {}

SECONDS_PER_QUESTION = 90
EXAM_RETRIEVAL_TOP_K = 16
EXAM_PARAS_PER_BATCH = 6
EXAM_MAX_GENERATION_CALLS = 8
TOPIC_COUNT_TOP_K = 25


@lru_cache(maxsize=1)
def _get_clients() -> tuple[Client, Any, Groq]:
    supa_url = os.getenv("SUPABASE_URL", "").strip()
    supa_key = os.getenv("SUPABASE_SERVICE_KEY", "").strip()
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    missing = [
        name
        for name, val in [
            ("SUPABASE_URL", supa_url),
            ("SUPABASE_SERVICE_KEY", supa_key),
            ("GEMINI_API_KEY", gemini_key),
            ("GROQ_API_KEY", groq_key),
        ]
        if not val
    ]
    if missing:
        raise HTTPException(
            status_code=503,
            detail=f"Service not configured yet. Missing environment variables: {', '.join(missing)}",
        )
    return (
        create_client(supa_url, supa_key),
        genai.Client(api_key=gemini_key),
        Groq(api_key=groq_key),
    )


# ---------------------------------------------------------------- auth + user data store

class AuthUser(BaseModel):
    id: str
    email: Optional[str] = None


AUTH_CACHE_SECONDS = 300
_AUTH_CACHE: dict[str, tuple[AuthUser, float]] = {}
_STORE_OVERRIDE: Optional[UserStore] = None  # tests set this to a MemoryUserStore


def _get_store() -> UserStore:
    if _STORE_OVERRIDE is not None:
        return _STORE_OVERRIDE
    supabase, _, _ = _get_clients()
    return SupabaseUserStore(supabase)


def current_user(authorization: Optional[str] = Header(default=None)) -> AuthUser:
    """Verify the Supabase login token sent by the frontend (Authorization: Bearer <token>)."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Please sign in to use BudgetPrep.")
    token = authorization.split(" ", 1)[1].strip()
    key = hashlib.sha256(token.encode()).hexdigest()
    cached = _AUTH_CACHE.get(key)
    if cached and cached[1] > time.time():
        return cached[0]
    supabase, _, _ = _get_clients()
    try:
        resp = supabase.auth.get_user(token)
        sb_user = getattr(resp, "user", None)
    except Exception:
        sb_user = None
    if sb_user is None:
        raise HTTPException(status_code=401, detail="Your session has expired. Please sign in again.")
    user = AuthUser(id=str(sb_user.id), email=getattr(sb_user, "email", None))
    if len(_AUTH_CACHE) > 5000:
        _AUTH_CACHE.clear()
    _AUTH_CACHE[key] = (user, time.time() + AUTH_CACHE_SECONDS)
    return user


def _record(kind: str, user: AuthUser, row: dict) -> None:
    """Best-effort history logging for study/doubt: a storage hiccup must not hide the answer."""
    try:
        store = _get_store()
        (store.record_study if kind == "study" else store.record_doubt)(user.id, row)
    except Exception:
        logger.exception("Could not save %s history for user %s", kind, user.id)


def _normalize_year(year: str) -> str:
    return (year or "").replace("–", "-").strip()


class StudyRequest(BaseModel):
    budget_year: str
    speech_type: Literal["Interim", "Full"] = "Full"
    topic: str


class HistoryTurn(BaseModel):
    """A previous question and its (already shown) answer, so follow-up doubts make sense."""

    question: str = Field(default="", max_length=300)
    answer: str = Field(default="", max_length=1500)


class AskRequest(BaseModel):
    budget_year: str
    speech_type: Literal["Interim", "Full"] = "Full"
    topic: str
    question: str = Field(min_length=5, max_length=300)
    history: list[HistoryTurn] = Field(default_factory=list, max_length=4)


class TimelineAskRequest(BaseModel):
    topic: str
    question: str = Field(min_length=5, max_length=300)
    history: list[HistoryTurn] = Field(default_factory=list, max_length=4)


class ExamSetupRequest(BaseModel):
    speeches: list[str] = Field(default_factory=lambda: ["2025–26 Full"])
    topics: list[str] = Field(default_factory=lambda: ["Agriculture"])
    question_count: int = Field(default=5, ge=1, le=20)
    rules_accepted: bool = False


class ExamAnswerRequest(BaseModel):
    question_id: str
    option_index: int = Field(ge=0, le=3)


class ExamSubmitRequest(BaseModel):
    terminated_reason: Optional[str] = None


@app.get("/")
def hello() -> dict:
    return {"message": "Hello from BudgetPrep"}


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "env": os.getenv("APP_ENV", "development")}


@app.get("/speeches")
def list_speeches() -> dict:
    years = []
    for y in PENDING_YEARS:
        years.append({"year": y.replace("-", "–"), "hasInterim": False, "pending": True})
    for y in reversed(AVAILABLE_YEARS):
        years.append({"year": y.replace("-", "–"), "hasInterim": y in INTERIM_YEARS, "pending": False})
    return {"years": years}


TOPIC_COUNTS_ERROR: dict[tuple[str, str], dict] = {}


def _topic_evidence_counts(budget_year: str, speech_type: str) -> Optional[dict[str, int]]:
    """Count paragraphs in one speech that pass the retrieval threshold for each topic.

    Returns None when the backend is not configured or the lookup fails, so the
    caller can show topics as "not yet checked" instead of inventing counts.
    """
    cache_key = (budget_year, speech_type)
    if cache_key in TOPIC_AVAILABILITY_CACHE:
        return TOPIC_AVAILABILITY_CACHE[cache_key]
    try:
        supabase, gemini_client, _ = _get_clients()
        counts: dict[str, int] = {}
        for t in TOPIC_CATALOG:
            vec = embed_query_cached(gemini_client, t["query_text"], cache=QUERY_EMBED_CACHE)
            hits = (
                supabase.rpc(
                    "match_chunks_by_speech",
                    {
                        "p_budget_year": budget_year,
                        "p_speech_type": speech_type,
                        "p_query_embedding": vec,
                        "p_match_count": TOPIC_COUNT_TOP_K,
                        "p_min_similarity": DEFAULT_MIN_SIMILARITY,
                    },
                ).execute().data
                or []
            )
            hits = [
                h
                for h in hits
                if h.get("budget_year") == budget_year and h.get("speech_type") == speech_type
            ]
            counts[t["name"]] = len(deduplicate_chunks(hits))
    except Exception as exc:
        err = classify_exception(exc, "gemini")
        if err is not None:
            TOPIC_COUNTS_ERROR[cache_key] = err.to_detail()
        return None
    TOPIC_COUNTS_ERROR.pop(cache_key, None)
    TOPIC_AVAILABILITY_CACHE[cache_key] = counts
    return counts


@app.get("/topics/catalog")
def topic_catalog() -> dict:
    """Names of all supported topics (no per-speech availability check)."""
    return {"topics": [{"id": t["id"], "name": t["name"], "icon": t["icon"]} for t in TOPIC_CATALOG]}


@app.get("/topics")
def list_topics(
    year: str = Query(default="2025-26"),
    speech: str = Query(default="Full"),
) -> dict:
    norm_year = _normalize_year(year)
    if norm_year in PENDING_YEARS or norm_year not in AVAILABLE_YEARS:
        raise HTTPException(status_code=404, detail=f"Speech {norm_year} ({speech}) is not available.")
    if speech == "Interim" and norm_year not in INTERIM_YEARS:
        raise HTTPException(status_code=422, detail=f"No Interim speech exists for {norm_year}.")

    counts = _topic_evidence_counts(norm_year, speech)
    topics = []
    for t in TOPIC_CATALOG:
        count = counts.get(t["name"]) if counts is not None else None
        # Same evidence gate as retrieval: a topic needs >= 2 matching paragraphs.
        available = True if count is None else count >= 2
        topics.append(
            {
                "id": t["id"],
                "name": t["name"],
                "icon": t["icon"],
                "paraCount": count,
                "description": t["description"]
                if available
                else "Fewer than 2 matching paragraphs in this speech.",
                "available": available,
            }
        )
    # Most-covered topics first; unavailable ones last.
    topics.sort(key=lambda x: (not x["available"], -(x["paraCount"] or 0)))
    if topics and topics[0]["available"]:
        topics[0]["featured"] = True
        topics[0]["subtitle"] = "Most covered" if counts is not None else "Topic"
    return {
        "budget_year": norm_year,
        "speech_type": speech,
        "counts_checked": counts is not None,
        "counts_notice": TOPIC_COUNTS_ERROR.get((norm_year, speech)) if counts is None else None,
        "topics": topics,
    }


@app.post("/study")
def study_topic(req: StudyRequest, user: AuthUser = Depends(current_user)) -> dict:
    res = _study_topic(req)
    _record(
        "study",
        user,
        {
            "budget_year": res["budget_year"],
            "speech_type": res["speech_type"],
            "topic": res["topic"],
            "status": res["status"],
            "summary_points": len(res.get("summary_points") or []),
            "mcqs": len(res.get("mcqs") or []),
        },
    )
    return res


def _study_topic(req: StudyRequest) -> dict:
    norm_year = _normalize_year(req.budget_year)
    sel = validate_selection(norm_year, req.speech_type, req.topic)
    if not sel.allowed:
        code = 404 if sel.status == "speech_unavailable" else 422
        raise HTTPException(status_code=code, detail=sel.message)

    supabase, gemini_client, groq_client = _get_clients()
    ret = _retrieve(
        supabase=supabase,
        gemini_client=gemini_client,
        budget_year=sel.budget_year,
        speech_type=sel.speech_type,
        topic=sel.topic,
        query_cache=QUERY_EMBED_CACHE,
    )
    if ret.status != "ok":
        return {
            "status": ret.status,
            "message": ret.message,
            "budget_year": sel.budget_year,
            "speech_type": sel.speech_type,
            "topic": sel.topic,
            "summary_points": [],
            "mcqs": [],
        }

    gen = generate_study_set(
        groq_client=groq_client,
        budget_year=sel.budget_year,
        speech_type=sel.speech_type,
        topic=sel.topic,
        chunks=ret.chunks,
        config=GEN_CONFIG,
        budget=DAILY_BUDGET,
    )
    _raise_generation_error(gen)
    if gen.status != "ok" or gen.data is None:
        return {
            "status": gen.status,
            "message": gen.message,
            "budget_year": sel.budget_year,
            "speech_type": sel.speech_type,
            "topic": sel.topic,
            "summary_points": [],
            "mcqs": [],
        }

    val = validate_study_set(gen.data, ret.chunks, sel.budget_year, sel.speech_type)
    chunk_meta = {str(c["para_no"]): c for c in ret.chunks}

    # Validated MCQs also feed the exam question pool for this speech + topic.
    if val.mcqs:
        _add_to_pool(sel.budget_year, sel.speech_type, sel.topic, val.mcqs, chunk_meta)

    if not val.summary_points:
        return {
            "status": "insufficient_source_material",
            "message": "No summary point could be verified against the retrieved paragraphs.",
            "budget_year": sel.budget_year,
            "speech_type": sel.speech_type,
            "topic": sel.topic,
            "summary_points": [],
            "mcqs": [],
        }

    mcq_ok = val.status == "ok"
    return {
        "status": "ok",
        "message": val.message,
        "mcq_status": "ok" if mcq_ok else "insufficient_source_material",
        "mcq_message": "5 validated MCQs."
        if mcq_ok
        else "The retrieved paragraphs did not support 5 verifiable MCQs for this topic.",
        "budget_year": sel.budget_year,
        "speech_type": sel.speech_type,
        "topic": sel.topic,
        "summary_points": [
            {
                "id": f"p{sp.para_no}-{idx}",
                "text": sp.text,
                "para_no": sp.para_no,
                "page": chunk_meta[sp.para_no]["page"],
                "speechLabel": f"{sel.budget_year} {sel.speech_type}",
                "officialUrl": chunk_meta[sp.para_no].get("official_url", "https://www.indiabudget.gov.in"),
                "featured": idx == 0,
            }
            for idx, sp in enumerate(val.summary_points)
        ],
        "mcqs": [asdict(m) for m in val.mcqs],
    }


ASK_TOP_K = 6


@app.post("/ask")
def ask_doubt(req: AskRequest, user: AuthUser = Depends(current_user)) -> dict:
    """Answer a student's doubt only from paragraphs of the selected speech."""
    res = _ask_doubt(req)
    _record(
        "doubt",
        user,
        {
            "budget_year": res["budget_year"],
            "speech_type": res["speech_type"],
            "topic": req.topic,
            "question": res["question"],
            "status": res["status"],
            "answer": [{"text": a["text"], "para_no": a["para_no"], "page": a["page"]} for a in res["answer"]],
        },
    )
    return res


ASK_AGENT_MAX_STEPS = 4
TIMELINE_AGENT_MAX_STEPS = 8


def _agent_search_fn(topic: str):
    """search_speech tool: speech-filtered semantic search, same threshold as the rest of the app."""

    def _search(speech_id: str, query: str) -> list[dict]:
        year, stype = parse_speech_id(speech_id)
        supabase, gemini_client, _ = _get_clients()
        ret = _retrieve(
            supabase=supabase,
            gemini_client=gemini_client,
            budget_year=year,
            speech_type=stype,
            topic=topic,
            top_k=ASK_TOP_K,
            min_evidence_chunks=1,
            query_cache=QUERY_EMBED_CACHE,
            query_text=query,
        )
        return ret.chunks if ret.status == "ok" else []

    return _search


def _agent_read_fn(speech_id: str, para_no: str) -> Optional[dict]:
    """read_paragraph tool: verbatim paragraph from the processed corpus."""
    return _lookup_paragraph(speech_id, para_no)


def _agent_steps(res: AgentResult) -> list[dict]:
    return [
        {
            "tool": s.tool,
            "speech_id": s.speech_id,
            "query": s.query,
            "para_no": s.para_no,
            "found": s.found,
            "note": s.note,
        }
        for s in res.steps
    ]


def _cited_item(res: AgentResult, sentence) -> dict:
    ch = res.evidence[(sentence.speech_id, sentence.para_no)]
    year, stype = parse_speech_id(sentence.speech_id)
    return {
        "text": sentence.text,
        "speech_id": sentence.speech_id,
        "year": year.replace("-", "–"),
        "speech_type": stype,
        "para_no": sentence.para_no,
        "page": ch.get("page"),
        "quote": ch.get("text", ""),
        "officialUrl": ch.get("official_url", "https://www.indiabudget.gov.in"),
    }


def _ask_doubt(req: AskRequest) -> dict:
    norm_year = _normalize_year(req.budget_year)
    sel = validate_selection(norm_year, req.speech_type, req.topic)
    if not sel.allowed:
        code = 404 if sel.status == "speech_unavailable" else 422
        raise HTTPException(status_code=code, detail=sel.message)
    question = " ".join(req.question.split())
    if len(question) < 5:
        raise HTTPException(status_code=422, detail="Please type a longer question.")

    base = {
        "budget_year": sel.budget_year,
        "speech_type": sel.speech_type,
        "question": question,
        "answer": [],
        "agent_steps": [],
    }
    not_found = (
        f"The {sel.budget_year} {sel.speech_type} Budget speech does not answer this question, "
        "so BudgetPrep cannot answer it. Ask about something announced in this speech."
    )

    _, _, groq_client = _get_clients()
    # The doubt agent may only search the ONE speech the student selected.
    res = run_agent(
        groq_client=groq_client,
        question=question,
        allowed_speech_ids=[speech_id_of(sel.budget_year, sel.speech_type)],
        search=_agent_search_fn(sel.topic),
        read=_agent_read_fn,
        mode="doubt",
        topic=sel.topic,
        history=[h.model_dump() for h in req.history],
        config=GEN_CONFIG,
        budget=DAILY_BUDGET,
        max_steps=ASK_AGENT_MAX_STEPS,
    )
    if res.status == "temporarily_unavailable":
        raise res.error or AIServiceError("service_error", res.message, 60)
    base["agent_steps"] = _agent_steps(res)
    if res.status == "not_answerable":
        return {**base, "status": "not_in_speech", "message": not_found}
    if res.status == "unverified":
        return {**base, "status": "not_in_speech", "message": res.message}
    if res.status != "ok":
        return {**base, "status": res.status, "message": res.message}
    return {
        **base,
        "status": "ok",
        "message": res.message,
        "answer": [_cited_item(res, s) for s in res.sentences],
    }


@app.post("/timeline/ask")
def ask_timeline(req: TimelineAskRequest, user: AuthUser = Depends(current_user)) -> dict:
    """Timeline agent: answers a cross-year question about one topic, citing each year's paragraph."""
    canonical = ALLOWED_TOPICS_LOWER.get(" ".join((req.topic or "").split()).lower())
    if canonical is None:
        raise HTTPException(status_code=422, detail=f"Off-topic or unsupported topic '{req.topic}'.")
    question = " ".join(req.question.split())
    if len(question) < 5:
        raise HTTPException(status_code=422, detail="Please type a longer question.")

    base = {"topic": canonical, "question": question, "answer": [], "agent_steps": []}
    _, _, groq_client = _get_clients()
    res = run_agent(
        groq_client=groq_client,
        question=question,
        allowed_speech_ids=[speech_id_of(y, t) for y, t in TIMELINE_SPEECHES],
        search=_agent_search_fn(canonical),
        read=_agent_read_fn,
        mode="timeline",
        topic=canonical,
        history=[h.model_dump() for h in req.history],
        config=GEN_CONFIG,
        budget=DAILY_BUDGET,
        max_steps=TIMELINE_AGENT_MAX_STEPS,
    )
    if res.status == "temporarily_unavailable":
        raise res.error or AIServiceError("service_error", res.message, 60)
    base["agent_steps"] = _agent_steps(res)
    if res.status == "not_answerable":
        return {
            **base,
            "status": "not_in_speech",
            "message": "The Budget speeches searched do not answer this question, so BudgetPrep cannot answer it.",
        }
    if res.status != "ok":
        return {**base, "status": "not_in_speech" if res.status == "unverified" else res.status, "message": res.message}
    return {**base, "status": "ok", "message": res.message, "answer": [_cited_item(res, s) for s in res.sentences]}


def _lookup_paragraph(speech_id: str, para: str) -> Optional[dict]:
    """Find one paragraph by speech id and printed number: local JSONL first, then Supabase."""
    local_chunks = Path(__file__).resolve().parent.parent / "data/processed/all_chunks.jsonl"
    if local_chunks.exists():
        with local_chunks.open("r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                row = json.loads(line)
                if row["speech_id"] == speech_id and str(row["para_no"]) == str(para):
                    return row

    # On Render the processed JSONL is not deployed (it is git-ignored), so read the
    # same paragraph from the Supabase chunks table instead.
    try:
        supabase, _, _ = _get_clients()
        resp = (
            supabase.table("chunks")
            .select("budget_year, speech_type, part, heading, para_no, page, page_end, official_url, text")
            .eq("speech_id", speech_id)
            .eq("para_no", str(para))
            .limit(1)
            .execute()
        )
        return (resp.data or [None])[0]
    except Exception:
        return None


@app.get("/source")
def get_source(
    year: str = Query(default="2025-26"),
    speech: str = Query(default="Full"),
    para: str = Query(default="22"),
) -> dict:
    norm_year = _normalize_year(year)
    speech_id = f"{norm_year}_{speech.lower()}"
    row = _lookup_paragraph(speech_id, para)
    if row:
        return {
            "speechBadge": f"{row['budget_year']} · {row['speech_type']} · {row['part']} · {row['heading']}",
            "paraNo": str(row["para_no"]),
            "page": str(row["page"]),
            "pageEnd": str(row["page_end"]),
            "verbatimText": row["text"],
            "officialUrl": row["official_url"],
        }

    raise HTTPException(status_code=404, detail=f"Paragraph {para} not found in {speech_id}.")


@app.get("/timeline")
def get_timeline(topic: str = Query(default="Agriculture"), user: AuthUser = Depends(current_user)) -> dict:
    supabase, gemini_client, groq_client = _get_clients()
    try:
        res = build_topic_timeline(
            supabase=supabase,
            gemini_client=gemini_client,
            groq_client=groq_client,
            topic=topic,
            config=GEN_CONFIG,
            budget=DAILY_BUDGET,
        )
    except AIServiceError:
        raise
    except Exception as exc:
        err = classify_exception(exc, "gemini")
        if err is not None:
            raise err from exc
        raise
    if res.status == "refused":
        raise HTTPException(status_code=422, detail=res.message)
    return {
        "status": res.status,
        "message": res.message,
        "topic": res.topic,
        "years": [
            {
                "speech_id": y.speech_id,
                "year": y.budget_year.replace("-", "–"),
                "speechLabel": f"{y.speech_type} · {y.note}" if y.status == "covered" else f"{y.speech_type} · Not covered",
                "covered": y.status == "covered",
                "summary": y.chunks[0]["text"][:200] + "..." if y.chunks else y.note,
                "paraNo": y.chunks[0]["para_no"] if y.chunks else None,
                "page": y.chunks[0]["page"] if y.chunks else None,
                "quote": y.chunks[0]["text"] if y.chunks else "",
            }
            for y in res.years
        ],
        "comparisons": [asdict(c) for c in res.comparisons],
        # First AI-limit problem hit while writing comparisons, so the UI can explain gaps.
        "ai_notice": next(
            (
                {"code": c.error_code, "message": c.error_message, "retry_after_seconds": c.retry_after_seconds}
                for c in res.comparisons
                if c.error_code
            ),
            None,
        ),
    }


def _allocate_question_times(questions: list[dict], total_seconds: int) -> list[int]:
    weights = {"recall": 1.0, "conceptual": 1.25, "numerical": 1.5}
    raw = [weights.get(q["complexity"], 1.0) for q in questions]
    weight_sum = sum(raw) or 1.0
    allocs = [int((w / weight_sum) * total_seconds) for w in raw]
    remainder = total_seconds - sum(allocs)
    for i in range(remainder):
        allocs[i % len(allocs)] += 1
    return allocs


def _pool_key(budget_year: str, speech_type: str, topic: str) -> str:
    return f"{budget_year}|{speech_type}|{topic}"


def _speech_label(budget_year: str, speech_type: str) -> str:
    return f"{budget_year.replace('-', '–')} {speech_type}"


def _add_to_pool(
    budget_year: str,
    speech_type: str,
    topic: str,
    validated: list,
    chunk_meta: dict[str, dict],
) -> int:
    """Add validated MCQs to the pool, skipping stems already present. Returns count added."""
    pool = QUESTION_POOL.setdefault(_pool_key(budget_year, speech_type, topic), [])
    seen = {normalize_for_match(q["question"]) for q in pool}
    added = 0
    for m in validated:
        norm = normalize_for_match(m.question)
        if norm in seen or m.para_no not in chunk_meta:
            continue
        seen.add(norm)
        pool.append(
            {
                "id": f"q-{uuid.uuid4().hex[:12]}",
                "speech": _speech_label(budget_year, speech_type),
                "topic": topic,
                "complexity": m.complexity,
                "para_no": m.para_no,
                "page": chunk_meta[m.para_no].get("page"),
                "question": m.question,
                "options": list(m.options),
                "correct_index": m.correct_index,
                "explanation": m.explanation,
            }
        )
        added += 1
    return added


def _grow_pool(
    budget_year: str, speech_type: str, topic: str, max_calls: int
) -> tuple[int, int, Optional[Any]]:
    """Generate and validate new MCQs for one speech+topic from a random paragraph sample.

    Returns (questions_added, generation_calls_used, note) where note is None, a
    message string, or an AIServiceError when the AI quota/rate limit was hit.
    """
    if max_calls <= 0:
        return 0, 0, None
    supabase, gemini_client, groq_client = _get_clients()
    ret = _retrieve(
        supabase=supabase,
        gemini_client=gemini_client,
        budget_year=budget_year,
        speech_type=speech_type,
        topic=topic,
        top_k=EXAM_RETRIEVAL_TOP_K,
        query_cache=QUERY_EMBED_CACHE,
    )
    if ret.status != "ok":
        return 0, 0, ret.message

    chunk_meta = {str(c["para_no"]): c for c in ret.chunks}
    added = 0
    calls = 0
    note = None
    while calls < max_calls:
        pool = QUESTION_POOL.get(_pool_key(budget_year, speech_type, topic), [])
        sample = random.sample(ret.chunks, min(EXAM_PARAS_PER_BATCH, len(ret.chunks)))
        gen = generate_study_set(
            groq_client=groq_client,
            budget_year=budget_year,
            speech_type=speech_type,
            topic=topic,
            chunks=sample,
            config=GEN_CONFIG,
            budget=DAILY_BUDGET,
            include_summary=False,
            avoid_questions=[q["question"] for q in pool],
            temperature=max(GEN_CONFIG.temperature, 0.6),
        )
        calls += 1
        if gen.status == "temporarily_unavailable":
            note = gen.error or AIServiceError("service_error", gen.message, 60)
            break
        if gen.status != "ok" or gen.data is None:
            continue
        seen = {normalize_for_match(q["question"]) for q in pool}
        valid, _ = validate_mcqs(gen.data.mcqs, sample, budget_year, speech_type, seen)
        added += _add_to_pool(budget_year, speech_type, topic, valid, chunk_meta)
        break  # one successful batch per call of _grow_pool; caller decides whether to continue
    return added, calls, note


def _parse_speech_label(label: str) -> tuple[str, str]:
    """'2025–26 Full' -> ('2025-26', 'Full')."""
    parts = (label or "").replace("–", "-").split()
    year = parts[0] if parts else ""
    stype = parts[1].capitalize() if len(parts) > 1 else "Full"
    return year, stype


def _shuffle_options(q: dict) -> dict:
    """Return an attempt copy of a pool question with its options in a random order."""
    order = list(range(len(q["options"])))
    random.shuffle(order)
    copy = dict(q)
    copy["options"] = [q["options"][i] for i in order]
    copy["correct_index"] = order.index(q["correct_index"])
    return copy


@app.post("/exam/setup")
def exam_setup(req: ExamSetupRequest, user: AuthUser = Depends(current_user)) -> dict:
    if not req.rules_accepted:
        raise HTTPException(status_code=422, detail="Pre-exam rules must be accepted before starting.")

    # 1. Resolve every (speech, topic) combination through the same allowlist gate.
    combos: list[tuple[str, str, str]] = []
    notes: list[str] = []
    for label in req.speeches or []:
        year, stype = _parse_speech_label(label)
        for topic in req.topics or []:
            sel = validate_selection(year, stype, topic)
            if sel.allowed:
                if (sel.budget_year, sel.speech_type, sel.topic) not in combos:
                    combos.append((sel.budget_year, sel.speech_type, sel.topic))
            else:
                notes.append(sel.message)
    if not combos:
        raise HTTPException(
            status_code=422,
            detail="Select at least one available speech and one supported topic. " + " ".join(notes),
        )

    need = req.question_count
    per_combo = math.ceil(need / len(combos))
    # Aim for a pool larger than what we serve, so repeat attempts get different questions.
    target_pool = per_combo * 2

    # 2. Grow pools with fresh, validated questions where they are too small.
    calls_left = EXAM_MAX_GENERATION_CALLS
    ai_error: Optional[AIServiceError] = None
    for _round in range(3):
        progressed = False
        for combo in combos:
            if calls_left <= 0:
                break
            pool = QUESTION_POOL.get(_pool_key(*combo), [])
            if len(pool) >= target_pool:
                continue
            try:
                added, used, note = _grow_pool(*combo, max_calls=1)
            except AIServiceError as exc:  # e.g. Gemini embedding quota during retrieval
                added, used, note = 0, 0, exc
            calls_left -= used
            progressed = progressed or added > 0
            if isinstance(note, AIServiceError):
                ai_error = note
                if note.code in QUOTA_CODES:
                    calls_left = 0  # stop calling the AI; serve what the pool already has
            elif note and note not in notes:
                notes.append(note)
        if calls_left <= 0 or not progressed:
            break

    # 3. Pick least-served questions from each combo (random tie-break), then shuffle.
    def _ranked(pool: list[dict]) -> list[dict]:
        return sorted(pool, key=lambda q: (SERVED_COUNT.get(q["id"], 0), random.random()))

    selected: list[dict] = []
    leftovers: list[dict] = []
    for combo in combos:
        ranked = _ranked(QUESTION_POOL.get(_pool_key(*combo), []))
        selected.extend(ranked[:per_combo])
        leftovers.extend(ranked[per_combo:])
    if len(selected) < need:
        selected.extend(_ranked(leftovers)[: need - len(selected)])
    random.shuffle(selected)
    selected = selected[:need]

    if not selected and ai_error is not None:
        raise ai_error
    if not selected:
        raise HTTPException(
            status_code=503,
            detail="No verifiable questions could be generated for this selection right now. "
            + " ".join(notes),
        )

    for q in selected:
        SERVED_COUNT[q["id"]] = SERVED_COUNT.get(q["id"], 0) + 1
    selected = [_shuffle_options(q) for q in selected]

    notice = None
    if len(selected) < need:
        notice = (
            f"Only {len(selected)} of {need} questions could be generated and verified against "
            "the selected speech paragraphs. The exam uses only these, rather than unsupported questions."
        )
        if ai_error is not None:
            notice += " " + ai_error.message

    total_seconds = len(selected) * SECONDS_PER_QUESTION
    allocs = _allocate_question_times(selected, total_seconds)

    attempt_id = str(uuid.uuid4())
    started_at = time.time()
    attempt = {
        "attempt_id": attempt_id,
        "speeches": req.speeches,
        "topics": req.topics,
        "requested_count": need,
        "started_at": started_at,
        "total_seconds": total_seconds,
        "questions": selected,
        "allocations": allocs,
        "answers": {},
        "terminated_reason": None,
        "submitted_at": None,
        "result": None,
    }
    try:
        _get_store().create_attempt(user.id, attempt)
    except HTTPException:
        raise
    except Exception:
        logger.exception("Could not save exam attempt for user %s", user.id)
        raise HTTPException(status_code=503, detail="Your exam could not be saved, so it was not started. Please try again.")

    client_questions = [
        {
            "id": q["id"],
            "speech": f"{q['speech']} · {q['topic']}",
            "complexity": q["complexity"].capitalize(),
            "allocatedSeconds": alloc,
            "question": q["question"],
            "options": q["options"],
        }
        for q, alloc in zip(selected, allocs)
    ]
    return {
        "attempt_id": attempt_id,
        "total_seconds": total_seconds,
        "requested_count": need,
        "notice": notice,
        "notice_code": ai_error.code if (notice and ai_error is not None) else None,
        "questions": client_questions,
    }


def _load_attempt(user: AuthUser, attempt_id: str) -> Optional[dict]:
    try:
        uuid.UUID(attempt_id)
    except ValueError:
        return None
    return _get_store().get_attempt(user.id, attempt_id)


@app.post("/exam/{attempt_id}/answer")
def exam_save_answer(attempt_id: str, req: ExamAnswerRequest, user: AuthUser = Depends(current_user)) -> dict:
    attempt = _load_attempt(user, attempt_id)
    if attempt is None:
        raise HTTPException(status_code=404, detail="Exam attempt not found.")
    if attempt["submitted_at"] is not None:
        raise HTTPException(status_code=409, detail="Exam attempt already submitted.")

    valid_ids = {q["id"] for q in attempt["questions"]}
    if req.question_id not in valid_ids:
        raise HTTPException(status_code=422, detail="Question does not belong to this attempt.")

    now = time.time()
    elapsed_total = now - attempt["started_at"]
    if elapsed_total > attempt["total_seconds"] + 2:
        raise HTTPException(status_code=409, detail="Exam deadline has passed.")

    _get_store().save_answer(user.id, attempt_id, req.question_id, req.option_index, now)
    return {"saved": True, "question_id": req.question_id}


def _score_attempt(attempt: dict, terminated_reason: Optional[str]) -> dict:
    now = time.time()
    attempt["submitted_at"] = now
    attempt["terminated_reason"] = terminated_reason

    base_total = 0.0
    bonus_total = 0.0
    correct_count = 0
    wrong_count = 0
    unanswered_count = 0
    items = []

    prev_ts = attempt["started_at"]
    for idx, (q, alloc) in enumerate(zip(attempt["questions"], attempt["allocations"]), 1):
        ans = attempt["answers"].get(q["id"])
        if ans is None:
            unanswered_count += 1
            items.append(
                {
                    "id": q["id"],
                    "label": f"Q{idx} · Unanswered (0.00)",
                    "correct": False,
                    "complexity": q["complexity"].capitalize(),
                    "paraNo": q["para_no"],
                    "page": q["page"],
                    "question": q["question"],
                    "userAnswer": "Not answered",
                    "correctAnswer": q["options"][q["correct_index"]],
                }
            )
            continue

        chosen = ans["option_index"]
        time_spent = max(0.0, ans["answered_at"] - prev_ts)
        prev_ts = ans["answered_at"]
        is_correct = chosen == q["correct_index"]

        if is_correct:
            correct_count += 1
            unused_share = max(0.0, (alloc - time_spent) / alloc) if alloc > 0 else 0.0
            q_bonus = round(0.5 * unused_share, 2)
            base_total += 1.0
            bonus_total += q_bonus
            items.append(
                {
                    "id": q["id"],
                    "label": f"Q{idx} · Correct (+1.00 + {q_bonus:.2f} bonus)",
                    "correct": True,
                    "complexity": q["complexity"].capitalize(),
                    "paraNo": q["para_no"],
                    "page": q["page"],
                    "question": q["question"],
                    "userAnswer": q["options"][chosen],
                    "explanation": q["explanation"],
                }
            )
        else:
            wrong_count += 1
            items.append(
                {
                    "id": q["id"],
                    "label": f"Q{idx} · Wrong (0.00)",
                    "correct": False,
                    "complexity": q["complexity"].capitalize(),
                    "paraNo": q["para_no"],
                    "page": q["page"],
                    "question": q["question"],
                    "userAnswer": q["options"][chosen],
                    "correctAnswer": q["options"][q["correct_index"]],
                }
            )

    total_q = len(attempt["questions"])
    accuracy_pct = round((correct_count / total_q) * 100) if total_q else 0
    elapsed_secs = min(attempt["total_seconds"], int(now - attempt["started_at"]))
    mm, ss = divmod(elapsed_secs, 60)
    tmm, tss = divmod(attempt["total_seconds"], 60)
    terminated = bool(terminated_reason)
    status_label = "Ended: left exam window" if terminated else "Completed"

    result = {
        "attempt_id": attempt["attempt_id"],
        "status": status_label,
        "subtitle": f"{', '.join(attempt['speeches'])} · {', '.join(attempt['topics'])} · {total_q} MCQs",
        "totalScore": f"{base_total + bonus_total:.2f}",
        "maxScore": f"{total_q * 1.5:.2f}",
        "baseMarks": f"{base_total:.2f}",
        "timeBonus": f"+{bonus_total:.2f}",
        "accuracy": f"{accuracy_pct}%",
        "countsSummary": f"{correct_count} Correct · {wrong_count} Wrong · {unanswered_count} Unanswered",
        "timeTaken": f"{mm:02d}:{ss:02d}",
        "totalDuration": f"{tmm:02d}:{tss:02d}",
        "integrityLabel": status_label,
        "integrityNote": "Auto-submitted on tab switch / blur" if terminated else "No tab switches detected",
        "items": items,
    }
    attempt["result"] = result
    attempt["stats"] = {
        "correct": correct_count,
        "wrong": wrong_count,
        "unanswered": unanswered_count,
        "accuracy_pct": accuracy_pct,
    }
    return result


@app.post("/exam/{attempt_id}/submit")
def exam_submit(attempt_id: str, req: ExamSubmitRequest, user: AuthUser = Depends(current_user)) -> dict:
    attempt = _load_attempt(user, attempt_id)
    if attempt is None:
        raise HTTPException(status_code=404, detail="Exam attempt not found.")
    if attempt["result"] is not None:
        return attempt["result"]
    result = _score_attempt(attempt, req.terminated_reason)
    _get_store().finish_attempt(user.id, attempt)
    return result


@app.get("/exam/{attempt_id}/results")
def exam_results(attempt_id: str, user: AuthUser = Depends(current_user)) -> dict:
    attempt = _load_attempt(user, attempt_id)
    if attempt is None or attempt["result"] is None:
        raise HTTPException(status_code=404, detail="Exam results not found.")
    return attempt["result"]


@app.get("/me")
def me(user: AuthUser = Depends(current_user)) -> dict:
    profile = _get_store().get_profile(user.id) or {}
    return {"id": user.id, "email": user.email, "full_name": profile.get("full_name"), "exam_target": profile.get("exam_target")}


@app.get("/dashboard")
def dashboard_summary(user: AuthUser = Depends(current_user)) -> dict:
    store = _get_store()
    return build_dashboard(store.activity(user.id), store.get_profile(user.id))
