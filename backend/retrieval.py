"""Phase 4: Speech-filtered semantic retrieval with strict evidence gate (no LLM)."""

from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass, field
from typing import Any, Literal, Optional

from dotenv import load_dotenv
from google import genai
from google.genai import types
from supabase import Client, create_client

from topics import topic_query_text

EMBED_MODEL = "gemini-embedding-001"
EMBED_DIM = 768
DEFAULT_TOP_K = 8
DEFAULT_MIN_SIMILARITY = 0.55
DEFAULT_MIN_EVIDENCE_CHUNKS = 2


@dataclass
class RetrievalResult:
    status: Literal["ok", "insufficient_source_material", "speech_unavailable"]
    message: str
    budget_year: str
    speech_type: str
    topic: str
    chunks: list[dict] = field(default_factory=list)


def sanitize_topic(topic: str) -> str:
    """Normalize and validate a free-text topic query."""
    cleaned = re.sub(r"\s+", " ", (topic or "").strip())
    if len(cleaned) < 2 or len(cleaned) > 120:
        raise ValueError("Topic query must be between 2 and 120 characters.")
    return cleaned


def l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0.0:
        raise ValueError("Zero-norm query embedding.")
    return [v / norm for v in vec]


def embed_query_cached(
    gemini_client: Any,
    topic: str,
    cache: Optional[dict[str, list[float]]] = None,
) -> list[float]:
    """Embed a topic query with RETRIEVAL_QUERY (768-dim, L2-normalised), using cache if provided."""
    key = topic.lower()
    if cache is not None and key in cache:
        return cache[key]

    resp = gemini_client.models.embed_content(
        model=EMBED_MODEL,
        contents=[topic],
        config=types.EmbedContentConfig(
            task_type="RETRIEVAL_QUERY",
            output_dimensionality=EMBED_DIM,
        ),
    )
    vec = l2_normalize(list(resp.embeddings[0].values))
    if len(vec) != EMBED_DIM:
        raise ValueError(f"Expected {EMBED_DIM}-dim query vector, got {len(vec)}")
    if cache is not None:
        cache[key] = vec
    return vec


def deduplicate_chunks(chunks: list[dict]) -> list[dict]:
    """Remove duplicate or near-duplicate chunk texts while preserving rank order."""
    seen: set[str] = set()
    unique: list[dict] = []
    for ch in chunks:
        norm_text = re.sub(r"\W+", " ", (ch.get("text") or "").lower()).strip()
        if not norm_text or norm_text in seen:
            continue
        seen.add(norm_text)
        unique.append(ch)
    return unique


def is_speech_available(supabase: Client, budget_year: str, speech_type: str) -> bool:
    """Verify that the requested (budget_year, speech_type) exists and is available."""
    resp = (
        supabase.table("speeches")
        .select("speech_id, status")
        .eq("budget_year", budget_year)
        .eq("speech_type", speech_type)
        .eq("status", "available")
        .limit(1)
        .execute()
    )
    return bool(resp.data)


def retrieve_for_topic(
    supabase: Client,
    gemini_client: Any,
    budget_year: str,
    speech_type: str,
    topic: str,
    top_k: int = DEFAULT_TOP_K,
    min_similarity: float = DEFAULT_MIN_SIMILARITY,
    min_evidence_chunks: int = DEFAULT_MIN_EVIDENCE_CHUNKS,
    query_cache: Optional[dict[str, list[float]]] = None,
    query_text: Optional[str] = None,
) -> RetrievalResult:
    """Run speech-filtered semantic search and enforce the strict evidence gate.

    ``query_text`` (e.g. a student's doubt question) is embedded instead of the
    topic's catalog query when given; the caller must length-check it.
    """
    if speech_type not in ("Interim", "Full"):
        raise ValueError(f"Invalid speech_type: {speech_type!r}")
    clean_topic = sanitize_topic(topic)

    if not is_speech_available(supabase, budget_year, speech_type):
        return RetrievalResult(
            status="speech_unavailable",
            message=f"Speech {budget_year} ({speech_type}) is not available.",
            budget_year=budget_year,
            speech_type=speech_type,
            topic=clean_topic,
        )

    # Embed the catalog's descriptive query text (bare topic names retrieve poorly)
    embed_text = query_text.strip() if query_text else topic_query_text(clean_topic)
    query_vec = embed_query_cached(gemini_client, embed_text, cache=query_cache)
    rpc_resp = supabase.rpc(
        "match_chunks_by_speech",
        {
            "p_budget_year": budget_year,
            "p_speech_type": speech_type,
            "p_query_embedding": query_vec,
            "p_match_count": top_k,
            "p_min_similarity": min_similarity,
        },
    ).execute()

    raw_hits = rpc_resp.data or []
    # Double-enforce threshold & speech isolation in Python as defense in depth
    filtered = [
        h
        for h in raw_hits
        if h.get("budget_year") == budget_year
        and h.get("speech_type") == speech_type
        and float(h.get("similarity", 0.0)) >= min_similarity
    ]
    unique_hits = deduplicate_chunks(filtered)

    if len(unique_hits) < min_evidence_chunks:
        return RetrievalResult(
            status="insufficient_source_material",
            message=(
                f"Insufficient source material for '{clean_topic}' in "
                f"{budget_year} ({speech_type})."
            ),
            budget_year=budget_year,
            speech_type=speech_type,
            topic=clean_topic,
            chunks=[],
        )

    return RetrievalResult(
        status="ok",
        message=f"Retrieved {len(unique_hits)} relevant paragraphs.",
        budget_year=budget_year,
        speech_type=speech_type,
        topic=clean_topic,
        chunks=unique_hits,
    )


def main() -> None:
    load_dotenv("backend/.env")
    load_dotenv(".env")
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    supa_url = os.getenv("SUPABASE_URL", "").strip()
    supa_key = os.getenv("SUPABASE_SERVICE_KEY", "").strip()
    if not (gemini_key and supa_url and supa_key):
        raise EnvironmentError(
            "Missing GEMINI_API_KEY, SUPABASE_URL, or SUPABASE_SERVICE_KEY in backend/.env."
        )

    gemini_client = genai.Client(api_key=gemini_key)
    supabase = create_client(supa_url, supa_key)
    cache: dict[str, list[float]] = {}

    for topic in ("Infrastructure", "Income Tax", "Agriculture"):
        res = retrieve_for_topic(
            supabase=supabase,
            gemini_client=gemini_client,
            budget_year="2025-26",
            speech_type="Full",
            topic=topic,
            top_k=5,
            query_cache=cache,
        )
        print(f"\n=== Topic: {topic} | status={res.status} ===")
        if res.status != "ok":
            print(" ", res.message)
            continue
        for idx, ch in enumerate(res.chunks[:5], 1):
            print(
                f"  {idx}. [Para {ch['para_no']} | Page {ch['page']} | sim={ch['similarity']:.3f}] "
                f"{ch['text'][:180]}..."
            )


if __name__ == "__main__":
    main()
