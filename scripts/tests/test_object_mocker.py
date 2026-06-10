"""
TDD RED: ObjectMocker
Tests written BEFORE implementation. All should FAIL initially.
"""
import ast
import pytest
from unittest.mock import MagicMock, AsyncMock

from scripts.agents.object_mocker import ObjectMocker


SAMPLE_FSM = {
    "states": ["Unauthenticated", "Authenticated", "SecurityLevelSet"],
    "transitions": [
        {"from": "Unauthenticated", "to": "Authenticated", "guard": "AUTH-1", "trigger": "POST login.php"},
        {"from": "Authenticated", "to": "SecurityLevelSet", "guard": "SEC-1", "trigger": "POST security.php"},
    ],
    "guards": {
        "AUTH-1": "session dvwaUserLoggedIn must be set",
        "SEC-1": "security in {low,medium,high,impossible}",
    },
    "mermaid_src": "stateDiagram-v2\n  [*] --> Unauthenticated",
}

ENTRY_POINTS = ["login.php", "security.php"]

SAMPLE_LLM_MOCK_CODE = """{
  "mocks": [
    {
      "class_name": "MockSession",
      "entry_point": "login.php",
      "code": "class MockSession:\\n    def __init__(self):\\n        self.data = {}\\n    def set(self, k, v):\\n        self.data[k] = v\\n    def get(self, k, d=None):\\n        return self.data.get(k, d)",
      "anota_hooks": ["ANOTA_TAINT(session, sanitization=[], Sink=[dvwaLogin])"]
    }
  ]
}"""


def make_mock_llm(content=SAMPLE_LLM_MOCK_CODE):
    llm = AsyncMock()
    resp = MagicMock()
    resp.content = content
    llm.ainvoke.return_value = resp
    return llm


class TestObjectMockerInit:
    def test_stores_llm(self):
        mocker = ObjectMocker(llm=make_mock_llm())
        assert mocker.llm is not None

    def test_default_max_retries_is_3(self):
        mocker = ObjectMocker(make_mock_llm())
        assert mocker.max_retries == 3


class TestObjectMockerGenerate:
    @pytest.mark.asyncio
    async def test_generate_mocks_returns_list(self):
        """generate_mocks() must return a list of mock specs."""
        mocker = ObjectMocker(make_mock_llm())
        result = await mocker.generate_mocks(SAMPLE_FSM, ENTRY_POINTS)
        assert isinstance(result, list)

    @pytest.mark.asyncio
    async def test_each_mock_has_required_keys(self):
        """Each mock spec must have: class_name, entry_point, code, anota_hooks."""
        mocker = ObjectMocker(make_mock_llm())
        mocks = await mocker.generate_mocks(SAMPLE_FSM, ENTRY_POINTS)
        required = {"class_name", "entry_point", "code", "anota_hooks"}
        for m in mocks:
            assert required.issubset(set(m.keys())), f"Mock missing keys: {set(m.keys())}"

    @pytest.mark.asyncio
    async def test_generated_code_is_valid_python(self):
        """The 'code' field in each mock must parse as valid Python."""
        mocker = ObjectMocker(make_mock_llm())
        mocks = await mocker.generate_mocks(SAMPLE_FSM, ENTRY_POINTS)
        for m in mocks:
            try:
                ast.parse(m["code"])
            except SyntaxError as e:
                pytest.fail(f"Generated code for {m['class_name']} is not valid Python: {e}")

    @pytest.mark.asyncio
    async def test_anota_hooks_is_list_of_strings(self):
        """anota_hooks must be a list of strings."""
        mocker = ObjectMocker(make_mock_llm())
        mocks = await mocker.generate_mocks(SAMPLE_FSM, ENTRY_POINTS)
        for m in mocks:
            assert isinstance(m["anota_hooks"], list)
            for hook in m["anota_hooks"]:
                assert isinstance(hook, str)

    @pytest.mark.asyncio
    async def test_anota_hooks_reference_anota_primitives(self):
        """At least one hook must reference a known ANOTA primitive."""
        mocker = ObjectMocker(make_mock_llm())
        mocks = await mocker.generate_mocks(SAMPLE_FSM, ENTRY_POINTS)
        known_primitives = {"ANOTA_TAINT", "ANOTA_WATCH", "ANOTA_EXECUTION", "ANOTA_SYSCALL"}
        all_hooks = " ".join(h for m in mocks for h in m["anota_hooks"])
        assert any(p in all_hooks for p in known_primitives), (
            f"No ANOTA primitive found in hooks: {all_hooks}"
        )

    @pytest.mark.asyncio
    async def test_returns_empty_list_on_total_llm_failure(self):
        """Never raise — return [] on full failure."""
        llm = AsyncMock()
        bad = MagicMock()
        bad.content = "not json"
        llm.ainvoke.return_value = bad
        mocker = ObjectMocker(llm, max_retries=2)
        result = await mocker.generate_mocks(SAMPLE_FSM, ENTRY_POINTS)
        assert result == []

    @pytest.mark.asyncio
    async def test_prompt_includes_fsm_states(self):
        """LLM prompt must include FSM state names."""
        llm = make_mock_llm()
        mocker = ObjectMocker(llm)
        await mocker.generate_mocks(SAMPLE_FSM, ENTRY_POINTS)
        prompt = llm.ainvoke.call_args[0][0]
        assert "Unauthenticated" in prompt
        assert "Authenticated" in prompt
