"""Shared fixtures: a pre-validated in-memory question pool so exam tests never call live APIs."""

import pytest

import main as api_main


def _pool_entry(i: int, topic: str = "Agriculture & Rural Development") -> dict:
    return {
        "id": f"q-test-{i}",
        "speech": "2025–26 Full",
        "topic": topic,
        "complexity": ["recall", "conceptual", "numerical"][i % 3],
        "para_no": str(10 + i),
        "page": 7,
        "question": f"Test question number {i}?",
        "options": [f"Option A{i}", f"Option B{i}", f"Option C{i}", f"Option D{i}"],
        "correct_index": 1,
        "explanation": f"Para {10 + i} supports option B{i}.",
    }


@pytest.fixture
def seeded_pool(monkeypatch):
    """Seed 12 validated agriculture questions and disable live generation."""
    key = api_main._pool_key("2025-26", "Full", "Agriculture & Rural Development")
    monkeypatch.setattr(api_main, "QUESTION_POOL", {key: [_pool_entry(i) for i in range(12)]})
    monkeypatch.setattr(api_main, "SERVED_COUNT", {})
    monkeypatch.setattr(api_main, "_grow_pool", lambda *a, **k: (0, 1, None))
    return api_main.QUESTION_POOL[key]


@pytest.fixture(autouse=True)
def memory_user_store(monkeypatch):
    """Every test gets a fresh in-memory user store instead of Supabase."""
    from user_store import MemoryUserStore

    store = MemoryUserStore()
    monkeypatch.setattr(api_main, "_STORE_OVERRIDE", store)
    return store
