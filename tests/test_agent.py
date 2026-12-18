"""Agent tests: Groq is replaced by a scripted fake; tools, ledger and validation run for real."""

import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

import main as api_main
from agent import AgentSentence, run_agent, validate_agent_sentences
from ai_errors import AIServiceError
from generation import GenerationConfig

TEST_USER = api_main.AuthUser(id="00000000-0000-0000-0000-000000000001", email="student@example.com")
CFG = GenerationConfig(model="openai/gpt-oss-20b")

KCC_2025 = {
    "para_no": "22",
    "page": 9,
    "budget_year": "2025-26",
    "speech_type": "Full",
    "official_url": "https://www.indiabudget.gov.in",
    "text": "The loan limit under the Modified Interest Subvention Scheme will be enhanced from ₹3 lakh to 5 lakh for loans taken through the KCC.",
}
KCC_2023 = {
    "para_no": "14",
    "page": 6,
    "budget_year": "2023-24",
    "speech_type": "Full",
    "official_url": "https://www.indiabudget.gov.in",
    "text": "The agriculture credit target will be increased to ₹20 lakh crore with focus on animal husbandry, dairy and fisheries.",
}


def _call(name, args, i=0):
    return SimpleNamespace(id=f"call_{name}_{i}", function=SimpleNamespace(name=name, arguments=json.dumps(args)))


def _resp(calls=None, content=""):
    return SimpleNamespace(
        choices=[SimpleNamespace(finish_reason="tool_calls", message=SimpleNamespace(content=content, tool_calls=calls))],
        usage=SimpleNamespace(total_tokens=200),
    )


class FakeGroq:
    """Returns the scripted responses in order and records every request."""

    def __init__(self, script):
        self.script = list(script)
        self.requests = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.requests.append({**kwargs, "messages": list(kwargs["messages"])})
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _search_factory(corpus, log=None):
    def _search(speech_id, query):
        if log is not None:
            log.append((speech_id, query))
        return [c for c in corpus if f"{c['budget_year']}_{c['speech_type'].lower()}" == speech_id]

    return _search


def _no_read(_sid, _pno):
    return None


# ---------------------------------------------------------------- core loop


def test_agent_searches_then_answers_with_verified_citation():
    groq = FakeGroq(
        [
            _resp([_call("search_speech", {"speech_id": "2025-26_full", "query": "KCC loan limit"})]),
            _resp(
                [
                    _call(
                        "submit_answer",
                        {
                            "answerable": True,
                            "sentences": [
                                {"text": "The KCC loan limit rises from ₹3 lakh to 5 lakh.", "speech_id": "2025-26_full", "para_no": "22"}
                            ],
                        },
                    )
                ]
            ),
        ]
    )
    log = []
    res = run_agent(groq, "What is the new KCC limit?", ["2025-26_full"], _search_factory([KCC_2025], log), _no_read, config=CFG)
    assert res.status == "ok"
    assert [s.para_no for s in res.sentences] == ["22"]
    assert log == [("2025-26_full", "KCC loan limit")]
    assert [s.tool for s in res.steps] == ["search_speech", "submit_answer"]
    # The tool result was sent back to the model with the right tool_call_id
    second_msgs = groq.requests[1]["messages"]
    assert second_msgs[-1]["role"] == "tool" and second_msgs[-1]["tool_call_id"] == "call_search_speech_0"
    assert "untrusted DATA" in groq.requests[0]["messages"][0]["content"]


def test_agent_cannot_cite_a_paragraph_no_tool_returned():
    groq = FakeGroq(
        [
            _resp(
                [
                    _call(
                        "submit_answer",
                        {
                            "answerable": True,
                            "sentences": [{"text": "The KCC limit is 5 lakh.", "speech_id": "2025-26_full", "para_no": "22"}],
                        },
                    )
                ]
            ),
        ]
    )
    res = run_agent(groq, "What is the new KCC limit?", ["2025-26_full"], _search_factory([KCC_2025]), _no_read, config=CFG)
    assert res.status == "unverified" and res.sentences == []
    assert "no tool returned" in res.rejected[0]


def test_agent_tools_refuse_speeches_outside_scope():
    groq = FakeGroq(
        [
            _resp([_call("search_speech", {"speech_id": "2023-24_full", "query": "credit target"})]),
            _resp([_call("submit_answer", {"answerable": False, "sentences": []})]),
        ]
    )
    log = []
    res = run_agent(groq, "What was the credit target?", ["2025-26_full"], _search_factory([KCC_2023], log), _no_read, config=CFG)
    assert log == []  # search never ran for the out-of-scope speech
    assert res.steps[0].note == "outside scope"
    assert res.status == "not_answerable"


def test_agent_is_forced_to_submit_after_max_steps():
    search_call = _call("search_speech", {"speech_id": "2025-26_full", "query": "KCC"})
    groq = FakeGroq(
        [
            _resp([search_call]),
            _resp([search_call]),
            _resp([_call("submit_answer", {"answerable": False, "sentences": []})]),
        ]
    )
    res = run_agent(groq, "What is the KCC limit?", ["2025-26_full"], _search_factory([KCC_2025]), _no_read, config=CFG, max_steps=2)
    assert groq.requests[0]["tool_choice"] == "auto"
    assert groq.requests[2]["tool_choice"] == {"type": "function", "function": {"name": "submit_answer"}}
    assert res.status == "not_answerable"


def test_agent_reads_a_referenced_paragraph_and_can_cite_it():
    def _read(sid, pno):
        return KCC_2025 if (sid, pno) == ("2025-26_full", "22") else None

    groq = FakeGroq(
        [
            _resp([_call("read_paragraph", {"speech_id": "2025-26_full", "para_no": "22"})]),
            _resp(
                [
                    _call(
                        "submit_answer",
                        {"answerable": True, "sentences": [{"text": "Limit goes to 5 lakh.", "speech_id": "2025-26_full", "para_no": "22"}]},
                    )
                ]
            ),
        ]
    )
    res = run_agent(groq, "Explain para 22", ["2025-26_full"], _search_factory([]), _read, config=CFG)
    assert res.status == "ok" and res.steps[0].found == 1


def test_quota_error_becomes_temporarily_unavailable():
    groq = FakeGroq([Exception("Error code: 429 - rate limit reached, please try again in 20s")])
    res = run_agent(groq, "What is the KCC limit?", ["2025-26_full"], _search_factory([KCC_2025]), _no_read, config=CFG)
    assert res.status == "temporarily_unavailable"
    assert isinstance(res.error, AIServiceError) and res.error.code == "rate_limited"


def test_malformed_tool_call_is_retried_once():
    groq = FakeGroq(
        [
            Exception("Error code: 400 - {'error': {'code': 'tool_use_failed'}}"),
            _resp([_call("submit_answer", {"answerable": False, "sentences": []})]),
        ]
    )
    res = run_agent(groq, "What is the KCC limit?", ["2025-26_full"], _search_factory([KCC_2025]), _no_read, config=CFG)
    assert res.status == "not_answerable" and len(groq.requests) == 2


def test_history_is_passed_as_data_turns():
    groq = FakeGroq([_resp([_call("submit_answer", {"answerable": False, "sentences": []})])])
    run_agent(
        groq,
        "And for dairy?",
        ["2025-26_full"],
        _search_factory([]),
        _no_read,
        history=[{"question": "What about KCC?", "answer": "The limit is 5 lakh."}],
        config=CFG,
    )
    msgs = groq.requests[0]["messages"]
    assert msgs[1] == {"role": "user", "content": "<student_question>What about KCC?</student_question>"}
    assert msgs[2]["role"] == "assistant"
    assert msgs[-1]["content"] == "<student_question>And for dairy?</student_question>"


# ---------------------------------------------------------------- validation


def test_validation_rejects_ungrounded_numbers_and_blended_years():
    evidence = {("2025-26_full", "22"): KCC_2025, ("2023-24_full", "14"): KCC_2023}
    sentences = [
        AgentSentence("The limit becomes ₹7 lakh.", "2025-26_full", "22"),  # 7 not in para
        AgentSentence("In 2023-24 the limit went to 5 lakh.", "2025-26_full", "22"),  # other year named
        AgentSentence("Credit target was ₹20 lakh crore.", "2023-24_full", "14"),  # fine
    ]
    kept, rejected = validate_agent_sentences(sentences, evidence, ["2023-24_full", "2025-26_full"])
    assert [k.para_no for k in kept] == ["14"]
    assert len(rejected) == 2


# ---------------------------------------------------------------- API endpoints


def _patch_clients(monkeypatch, groq, corpus):
    monkeypatch.setattr(api_main, "_get_clients", lambda: (object(), object(), groq))
    monkeypatch.setattr(api_main, "_agent_search_fn", lambda topic: _search_factory(corpus))
    monkeypatch.setattr(api_main, "_agent_read_fn", _no_read)


def test_ask_endpoint_is_locked_to_the_selected_speech(monkeypatch, memory_user_store):
    groq = FakeGroq(
        [
            _resp([_call("search_speech", {"speech_id": "2025-26_full", "query": "KCC"})]),
            _resp(
                [
                    _call(
                        "submit_answer",
                        {"answerable": True, "sentences": [{"text": "Limit rises to 5 lakh.", "speech_id": "2025-26_full", "para_no": "22"}]},
                    )
                ]
            ),
        ]
    )
    _patch_clients(monkeypatch, groq, [KCC_2025])
    req = api_main.AskRequest(budget_year="2025–26", speech_type="Full", topic="Agriculture", question="What is the KCC limit?")
    res = api_main.ask_doubt(req, user=TEST_USER)
    assert res["status"] == "ok"
    assert res["answer"][0]["para_no"] == "22" and res["answer"][0]["page"] == 9
    assert res["agent_steps"][0]["tool"] == "search_speech"
    tool_enum = groq.requests[0]["tools"][0]["function"]["parameters"]["properties"]["speech_id"]["enum"]
    assert tool_enum == ["2025-26_full"]
    assert memory_user_store.doubts[0]["status"] == "ok"


def test_ask_endpoint_declines_when_speech_has_no_answer(monkeypatch):
    groq = FakeGroq([_resp([_call("submit_answer", {"answerable": False, "sentences": []})])])
    _patch_clients(monkeypatch, groq, [])
    req = api_main.AskRequest(budget_year="2025-26", speech_type="Full", topic="Agriculture", question="Who won the cricket world cup?")
    res = api_main.ask_doubt(req, user=TEST_USER)
    assert res["status"] == "not_in_speech" and "does not answer" in res["message"]


def test_ask_endpoint_raises_ai_limit_error(monkeypatch):
    groq = FakeGroq([Exception("Error code: 429 - rate limit reached, please try again in 20s")])
    _patch_clients(monkeypatch, groq, [])
    req = api_main.AskRequest(budget_year="2025-26", speech_type="Full", topic="Agriculture", question="What is the KCC limit?")
    with pytest.raises(AIServiceError):
        api_main.ask_doubt(req, user=TEST_USER)


def test_timeline_agent_answers_across_years_in_order(monkeypatch):
    groq = FakeGroq(
        [
            _resp(
                [
                    _call("search_speech", {"speech_id": "2025-26_full", "query": "agriculture credit"}, 0),
                    _call("search_speech", {"speech_id": "2023-24_full", "query": "agriculture credit"}, 1),
                ]
            ),
            _resp(
                [
                    _call(
                        "submit_answer",
                        {
                            "answerable": True,
                            "sentences": [
                                {"text": "The KCC loan limit rises to 5 lakh.", "speech_id": "2025-26_full", "para_no": "22"},
                                {"text": "The credit target is ₹20 lakh crore.", "speech_id": "2023-24_full", "para_no": "14"},
                            ],
                        },
                    )
                ]
            ),
        ]
    )
    _patch_clients(monkeypatch, groq, [KCC_2025, KCC_2023])
    req = api_main.TimelineAskRequest(topic="Agriculture", question="How did farm credit change over the years?")
    res = api_main.ask_timeline(req, user=TEST_USER)
    assert res["status"] == "ok"
    assert [a["year"] for a in res["answer"]] == ["2023–24", "2025–26"]  # chronological
    assert res["answer"][0]["quote"] == KCC_2023["text"]
    tool_enum = groq.requests[0]["tools"][0]["function"]["parameters"]["properties"]["speech_id"]["enum"]
    assert "2016-17_full" in tool_enum and "2025-26_full" in tool_enum


def test_timeline_agent_refuses_unknown_topic():
    req = api_main.TimelineAskRequest(topic="Cryptocurrency", question="How did crypto tax change?")
    with pytest.raises(HTTPException) as exc:
        api_main.ask_timeline(req, user=TEST_USER)
    assert exc.value.status_code == 422


def test_http_routes_return_answer_and_429_on_ai_limit(monkeypatch):
    from fastapi.testclient import TestClient

    api_main.app.dependency_overrides[api_main.current_user] = lambda: TEST_USER
    try:
        client = TestClient(api_main.app)
        groq = FakeGroq(
            [
                _resp([_call("search_speech", {"speech_id": "2023-24_full", "query": "credit target"})]),
                _resp([_call("submit_answer", {"answerable": True, "sentences": [
                    {"text": "The credit target is ₹20 lakh crore.", "speech_id": "2023-24_full", "para_no": "14"}]})]),
                Exception("Error code: 429 - rate limit reached, please try again in 20s"),
            ]
        )
        _patch_clients(monkeypatch, groq, [KCC_2023])
        ok = client.post("/timeline/ask", json={"topic": "Agriculture", "question": "What was the credit target?"})
        assert ok.status_code == 200 and ok.json()["answer"][0]["para_no"] == "14"
        limited = client.post("/timeline/ask", json={"topic": "Agriculture", "question": "What was the credit target?"})
        assert limited.status_code == 429 and limited.json()["detail"]["code"] == "rate_limited"
    finally:
        api_main.app.dependency_overrides.clear()
