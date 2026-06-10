"""
TDD RED: StateDiagramBuilder
Tests written BEFORE implementation. All should FAIL initially.
"""
import pytest
from unittest.mock import MagicMock, AsyncMock

from scripts.agents.state_diagram_builder import StateDiagramBuilder


SAMPLE_RULES = [
    {"id": "AUTH-1", "condition": "dvwaUserLoggedIn in session", "enforcement_point": "dvwaPageStartup", "sink": "index.php", "confidence": 0.95},
    {"id": "SEC-1", "condition": "security level from $_SESSION['security']", "enforcement_point": "dvwaSecurityLevelGet", "sink": "all vuln pages", "confidence": 0.9},
    {"id": "CSRF-1", "condition": "user_token matches session_token", "enforcement_point": "checkToken", "sink": "security.php", "confidence": 0.85},
]

SAMPLE_LLM_FSM = """{
  "states": ["Unauthenticated", "Authenticated", "SecurityLevelSet"],
  "transitions": [
    {"from": "Unauthenticated", "to": "Authenticated", "guard": "AUTH-1", "trigger": "POST login.php"},
    {"from": "Authenticated", "to": "SecurityLevelSet", "guard": "SEC-1 + CSRF-1", "trigger": "POST security.php"}
  ],
  "guards": {"AUTH-1": "session dvwaUserLoggedIn must be set", "SEC-1": "security in {low,medium,high,impossible}"},
  "mermaid_src": "stateDiagram-v2\\n  [*] --> Unauthenticated\\n  Unauthenticated --> Authenticated : POST login.php [AUTH-1]"
}"""


def make_mock_llm(content=SAMPLE_LLM_FSM):
    llm = AsyncMock()
    resp = MagicMock()
    resp.content = content
    llm.ainvoke.return_value = resp
    return llm


class TestStateDiagramBuilderInit:
    def test_stores_llm(self):
        llm = make_mock_llm()
        builder = StateDiagramBuilder(llm=llm)
        assert builder.llm is llm

    def test_default_max_retries_is_3(self):
        builder = StateDiagramBuilder(make_mock_llm())
        assert builder.max_retries == 3


class TestStateDiagramBuilderBuild:
    @pytest.mark.asyncio
    async def test_build_returns_dict(self):
        """build() must return a dict."""
        builder = StateDiagramBuilder(make_mock_llm())
        result = await builder.build(SAMPLE_RULES, target="dvwa")
        assert isinstance(result, dict)

    @pytest.mark.asyncio
    async def test_build_has_required_top_level_keys(self):
        """Result must contain: states, transitions, guards, mermaid_src."""
        builder = StateDiagramBuilder(make_mock_llm())
        result = await builder.build(SAMPLE_RULES, target="dvwa")
        for key in ("states", "transitions", "guards", "mermaid_src"):
            assert key in result, f"Missing key: {key}"

    @pytest.mark.asyncio
    async def test_states_is_non_empty_list(self):
        builder = StateDiagramBuilder(make_mock_llm())
        result = await builder.build(SAMPLE_RULES, target="dvwa")
        assert isinstance(result["states"], list)
        assert len(result["states"]) > 0

    @pytest.mark.asyncio
    async def test_transitions_have_from_to_trigger_guard(self):
        """Each transition must have: from, to, trigger, guard."""
        builder = StateDiagramBuilder(make_mock_llm())
        result = await builder.build(SAMPLE_RULES, target="dvwa")
        for t in result["transitions"]:
            assert "from" in t and "to" in t and "trigger" in t and "guard" in t

    @pytest.mark.asyncio
    async def test_mermaid_src_starts_with_statediagram(self):
        """mermaid_src must be a valid stateDiagram-v2 string."""
        builder = StateDiagramBuilder(make_mock_llm())
        result = await builder.build(SAMPLE_RULES, target="dvwa")
        assert result["mermaid_src"].startswith("stateDiagram")

    @pytest.mark.asyncio
    async def test_build_returns_fallback_on_total_llm_failure(self):
        """Never raise — return minimal safe dict on full LLM failure."""
        llm = AsyncMock()
        bad = MagicMock()
        bad.content = "not json"
        llm.ainvoke.return_value = bad
        builder = StateDiagramBuilder(llm, max_retries=2)
        result = await builder.build(SAMPLE_RULES, target="dvwa")
        assert "states" in result
        assert "error" in result or isinstance(result["states"], list)

    @pytest.mark.asyncio
    async def test_build_prompt_contains_rule_ids(self):
        """The LLM prompt must include the rule IDs from the input."""
        llm = make_mock_llm()
        builder = StateDiagramBuilder(llm)
        await builder.build(SAMPLE_RULES, target="dvwa")
        call_prompt = llm.ainvoke.call_args[0][0]
        assert "AUTH-1" in call_prompt
        assert "SEC-1" in call_prompt
