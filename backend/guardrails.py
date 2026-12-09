"""Phase 6: Pre-retrieval allowlist gate and post-LLM deterministic validator."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal, Optional

from generation import AnswerSentence, GeneratedStudySet, MCQItem, SummaryPoint
from topics import TOPIC_CATALOG, all_topic_names

AVAILABLE_YEARS: tuple[str, ...] = (
    "2016-17",
    "2017-18",
    "2018-19",
    "2019-20",
    "2020-21",
    "2021-22",
    "2022-23",
    "2023-24",
    "2024-25",
    "2025-26",
)
PENDING_YEARS: tuple[str, ...] = ("2026-27",)
INTERIM_YEARS: frozenset[str] = frozenset({"2019-20", "2024-25"})

# Topic allowlist comes from the single catalog in topics.py (canonical names + aliases).
ALLOWED_TOPICS: tuple[str, ...] = tuple(all_topic_names())
ALLOWED_TOPICS_LOWER: dict[str, str] = {}
for _t in TOPIC_CATALOG:
    for _n in (_t["name"], _t["id"], *_t["aliases"]):
        ALLOWED_TOPICS_LOWER.setdefault(_n.lower(), _t["name"])

BANNED_OPTION_PHRASES = (
    "all of the above",
    "none of the above",
    "both a and b",
    "both (a) and (b)",
    "both a & b",
)
NEGATIVE_STEM_RE = re.compile(r"\b(not|except|incorrect|false|neither)\b", re.IGNORECASE)
NUMBER_TOKEN_RE = re.compile(r"\d+(?:,\d+)*(?:\.\d+)?")


@dataclass
class SelectionCheck:
    allowed: bool
    status: Literal["ok", "refused", "speech_unavailable"]
    message: str
    budget_year: str
    speech_type: str
    topic: str


@dataclass
class ValidatedMCQ:
    question: str
    options: list[str]
    correct_index: int
    explanation: str
    para_no: str
    complexity: str
    checks_passed: list[str]


@dataclass
class ValidationResult:
    status: Literal["ok", "insufficient_source_material"]
    message: str
    summary_points: list[SummaryPoint] = field(default_factory=list)
    mcqs: list[ValidatedMCQ] = field(default_factory=list)
    rejected_reasons: list[str] = field(default_factory=list)


def validate_selection(budget_year: str, speech_type: str, topic: str) -> SelectionCheck:
    """Pre-retrieval allowlist gate: refuse off-topic, unknown, or unsupported selections."""
    year = (budget_year or "").strip()
    stype = (speech_type or "").strip()
    raw_topic = re.sub(r"\s+", " ", (topic or "").strip())

    if year in PENDING_YEARS:
        return SelectionCheck(
            allowed=False,
            status="speech_unavailable",
            message=f"Budget speech for {year} is not yet available.",
            budget_year=year,
            speech_type=stype,
            topic=raw_topic,
        )

    if year not in AVAILABLE_YEARS:
        return SelectionCheck(
            allowed=False,
            status="refused",
            message=f"Unsupported budget year '{year}'. Choose from 2016-17 to 2025-26.",
            budget_year=year,
            speech_type=stype,
            topic=raw_topic,
        )

    if stype not in ("Interim", "Full"):
        return SelectionCheck(
            allowed=False,
            status="refused",
            message=f"Invalid speech type '{stype}'. Must be 'Interim' or 'Full'.",
            budget_year=year,
            speech_type=stype,
            topic=raw_topic,
        )

    if stype == "Interim" and year not in INTERIM_YEARS:
        return SelectionCheck(
            allowed=False,
            status="refused",
            message=f"No Interim Budget speech exists for {year}; select 'Full'.",
            budget_year=year,
            speech_type=stype,
            topic=raw_topic,
        )

    canonical_topic = ALLOWED_TOPICS_LOWER.get(raw_topic.lower())
    if canonical_topic is None:
        return SelectionCheck(
            allowed=False,
            status="refused",
            message=f"Off-topic or unsupported topic '{raw_topic}'. Select a topic from the Budget catalog.",
            budget_year=year,
            speech_type=stype,
            topic=raw_topic,
        )

    return SelectionCheck(
        allowed=True,
        status="ok",
        message="Selection allowed.",
        budget_year=year,
        speech_type=stype,
        topic=canonical_topic,
    )


def normalize_for_match(text: str) -> str:
    """Normalize currency symbols, Indian commas, percent phrases, and whitespace."""
    s = (text or "").lower()
    s = s.replace("₹", " rs ").replace("rs.", " rs ").replace("per cent", "%").replace("percent", "%")
    # Remove commas inside numbers: 1,50,000 -> 150000
    s = re.sub(r"(?<=\d),(?=\d)", "", s)
    # Collapse spaces between rs/number or number/%: "rs 5" -> "rs5", "5 %" -> "5%"
    s = re.sub(r"\brs\s+(?=\d)", "rs", s)
    s = re.sub(r"(?<=\d)\s+%", "%", s)
    s = re.sub(r"[^\w%.\s]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def extract_numbers(text: str) -> set[str]:
    """Extract normalized numeric tokens (e.g. '1,50,000' -> '150000', '5.0' -> '5.0')."""
    cleaned = re.sub(r"(?<=\d),(?=\d)", "", text or "")
    return set(NUMBER_TOKEN_RE.findall(cleaned))


def _metadata_exempt_numbers(budget_year: str, para_no: str, page: Optional[int]) -> set[str]:
    exempt = set(NUMBER_TOKEN_RE.findall(budget_year))
    exempt.update(NUMBER_TOKEN_RE.findall(str(para_no)))
    if page is not None:
        exempt.add(str(page))
    return exempt


def _validate_mcq(
    mcq: MCQItem,
    retrieved_by_para: dict[str, dict],
    budget_year: str,
    speech_type: str,
    seen_questions: set[str],
) -> tuple[Optional[ValidatedMCQ], Optional[str]]:
    checks: list[str] = []

    para_no = str(mcq.para_no).strip()
    chunk = retrieved_by_para.get(para_no)
    if chunk is None:
        return None, f"Cited para_no '{para_no}' was not in retrieved set."
    checks.append("citation_in_retrieved")

    if chunk.get("budget_year") != budget_year or chunk.get("speech_type") != speech_type:
        return None, f"Cross-speech citation detected for para_no '{para_no}'."
    checks.append("speech_match")

    if len(mcq.options) != 4 or not (0 <= mcq.correct_index <= 3):
        return None, "MCQ must have exactly 4 options and a valid correct_index (0-3)."

    norm_options = [re.sub(r"\brs(?=\d)", "", normalize_for_match(opt)) for opt in mcq.options]
    if any(not o for o in norm_options) or len(set(norm_options)) != 4:
        return None, "MCQ options must be non-empty and all 4 must be distinct."
    checks.append("four_distinct_options")

    q_norm = normalize_for_match(mcq.question)
    if not q_norm or q_norm in seen_questions:
        return None, "Duplicate or empty question stem."

    if NEGATIVE_STEM_RE.search(mcq.question):
        return None, "Negative question stems (NOT/except/incorrect) are rejected."

    joined_opts_lower = " ".join(opt.lower() for opt in mcq.options)
    if any(phrase in joined_opts_lower or phrase in mcq.question.lower() for phrase in BANNED_OPTION_PHRASES):
        return None, "Banned option phrase ('all/none of the above', 'both A and B') rejected."
    checks.append("no_banned_patterns")

    para_norm = normalize_for_match(chunk["text"])
    correct_opt = mcq.options[mcq.correct_index]
    correct_norm = normalize_for_match(correct_opt)
    # Also allow matching without leading 'rs' prefix if the source omits ₹ (e.g. 2019-20)
    correct_no_rs = re.sub(r"^rs(?=\d)", "", correct_norm).strip()
    if correct_norm not in para_norm and (not correct_no_rs or correct_no_rs not in para_norm):
        return None, f"Correct answer '{correct_opt}' not found in cited para {para_no}."
    checks.append("answer_in_paragraph")

    para_numbers = extract_numbers(chunk["text"])
    exempt = _metadata_exempt_numbers(budget_year, para_no, chunk.get("page"))
    cited_numbers = extract_numbers(f"{mcq.question} {correct_opt} {mcq.explanation}")
    ungrounded = cited_numbers - para_numbers - exempt
    if ungrounded:
        return None, f"Ungrounded number(s) {sorted(ungrounded)} not found in para {para_no}."
    checks.append("numbers_in_paragraph")

    seen_questions.add(q_norm)
    return (
        ValidatedMCQ(
            question=mcq.question.strip(),
            options=[o.strip() for o in mcq.options],
            correct_index=mcq.correct_index,
            explanation=mcq.explanation.strip(),
            para_no=para_no,
            complexity=mcq.complexity,
            checks_passed=checks,
        ),
        None,
    )


def validate_summary_points(
    generated: GeneratedStudySet,
    retrieved_by_para: dict[str, dict],
    budget_year: str,
    speech_type: str,
    rejected: list[str],
) -> list[SummaryPoint]:
    """Keep only summary points that cite a retrieved paragraph and use only its numbers."""
    valid_summary: list[SummaryPoint] = []
    seen: set[str] = set()
    for sp in generated.summary_points:
        pno = str(sp.para_no).strip()
        text = (sp.text or "").strip()
        ch = retrieved_by_para.get(pno)
        if ch is None:
            rejected.append(f"Summary point cited unretrieved para_no '{pno}'.")
            continue
        if ch.get("budget_year") != budget_year or ch.get("speech_type") != speech_type:
            rejected.append(f"Summary point cited cross-speech para_no '{pno}'.")
            continue
        if not text:
            continue
        exempt = _metadata_exempt_numbers(budget_year, pno, ch.get("page"))
        ungrounded = extract_numbers(text) - extract_numbers(ch["text"]) - exempt
        if ungrounded:
            rejected.append(f"Summary point has ungrounded number(s) {sorted(ungrounded)} for para {pno}.")
            continue
        norm = normalize_for_match(text)
        if norm in seen:
            continue
        seen.add(norm)
        valid_summary.append(SummaryPoint(text=text, para_no=pno))
    return valid_summary


def validate_mcqs(
    mcqs: list[MCQItem],
    retrieved_chunks: list[dict],
    budget_year: str,
    speech_type: str,
    seen_questions: Optional[set[str]] = None,
) -> tuple[list[ValidatedMCQ], list[str]]:
    """Validate MCQ candidates against retrieved chunks. Returns (valid, rejected_reasons).

    Pass a shared ``seen_questions`` set to reject stems already in a question pool.
    """
    retrieved_by_para = {str(ch["para_no"]).strip(): ch for ch in retrieved_chunks}
    seen = seen_questions if seen_questions is not None else set()
    valid: list[ValidatedMCQ] = []
    rejected: list[str] = []
    for mcq in mcqs:
        item, err = _validate_mcq(mcq, retrieved_by_para, budget_year, speech_type, seen)
        if item is not None:
            valid.append(item)
        elif err:
            rejected.append(err)
    return valid, rejected


def validate_study_set(
    generated: GeneratedStudySet,
    retrieved_chunks: list[dict],
    budget_year: str,
    speech_type: str,
    required_mcqs: int = 5,
) -> ValidationResult:
    """Validate LLM summary points and MCQs against retrieved chunks; drop failed items.

    The MCQ rule is all-or-nothing (fewer than ``required_mcqs`` valid MCQs ->
    status insufficient_source_material and no MCQs), but validated summary
    points are still returned so the study summary can be shown on its own.
    """
    retrieved_by_para: dict[str, dict] = {
        str(ch["para_no"]).strip(): ch for ch in retrieved_chunks
    }
    rejected: list[str] = []

    valid_summary = validate_summary_points(
        generated, retrieved_by_para, budget_year, speech_type, rejected
    )
    valid_mcqs, mcq_rejected = validate_mcqs(
        generated.mcqs, retrieved_chunks, budget_year, speech_type
    )
    rejected.extend(mcq_rejected)

    if not valid_summary or len(valid_mcqs) < required_mcqs:
        return ValidationResult(
            status="insufficient_source_material",
            message=(
                f"Insufficient validated material: {len(valid_summary)} summary points, "
                f"{len(valid_mcqs)}/{required_mcqs} valid MCQs."
            ),
            summary_points=valid_summary,
            mcqs=[],
            rejected_reasons=rejected,
        )

    return ValidationResult(
        status="ok",
        message="Study set validated.",
        summary_points=valid_summary,
        mcqs=valid_mcqs[:required_mcqs],
        rejected_reasons=rejected,
    )


def validate_answer_sentences(
    sentences: list[AnswerSentence],
    retrieved_chunks: list[dict],
    budget_year: str,
    speech_type: str,
) -> tuple[list[AnswerSentence], list[str]]:
    """Keep only answer sentences that cite a retrieved same-speech paragraph and use only its numbers."""
    retrieved_by_para = {str(ch["para_no"]).strip(): ch for ch in retrieved_chunks}
    kept: list[AnswerSentence] = []
    rejected: list[str] = []
    for s in sentences:
        pno = str(s.para_no).strip()
        text = (s.text or "").strip()
        ch = retrieved_by_para.get(pno)
        if not text:
            continue
        if ch is None:
            rejected.append(f"Answer sentence cited unretrieved para_no '{pno}'.")
            continue
        if ch.get("budget_year") != budget_year or ch.get("speech_type") != speech_type:
            rejected.append(f"Answer sentence cited cross-speech para_no '{pno}'.")
            continue
        exempt = _metadata_exempt_numbers(budget_year, pno, ch.get("page"))
        ungrounded = extract_numbers(text) - extract_numbers(ch["text"]) - exempt
        if ungrounded:
            rejected.append(f"Answer sentence has ungrounded number(s) {sorted(ungrounded)} for para {pno}.")
            continue
        kept.append(AnswerSentence(text=text, para_no=pno))
    return kept, rejected
