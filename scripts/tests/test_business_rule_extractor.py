"""
TDD RED: BusinessRuleExtractor
Tests written BEFORE implementation. All should FAIL initially.
"""
import pytest
import asyncio
from unittest.mock import MagicMock, patch, AsyncMock

# --- Import target (will fail until implemented) ---
from scripts.agents.business_rule_extractor import BusinessRuleExtractor


# ---------- Fixtures ----------

SAMPLE_LLM_RESPONSE = """
{
  "rules": [
    {
      "id": "AUTH-1",
      "condition": "dvwaUserLoggedIn is set in session",
      "enforcement_point": "dvwaPageStartup",
      "sink": "index.php",
      "confidence": 0.95
    },
    {
      "id": "SEC-1",
      "condition": "security level read from $_SESSION['security']",
      "enforcement_point": "dvwaSecurityLevelGet",
      "sink": "all vulnerability pages",
      "confidence": 0.9
    }
  ]
}
"""

def make_mock_codebase():
    client = MagicMock()
    client.search.return_value = [
        {"name": "dvwaPageStartup", "file_path": "dvwa/includes/dvwaPage.inc.php"},
        {"name": "dvwaSecurityLevelGet", "file_path": "dvwa/includes/dvwaPage.inc.php"},
    ]
    client.get_core_logic.return_value = [
        {"name": "dvwaLogin", "in_degree": 5},
        {"name": "checkToken", "in_degree": 4},
    ]
    return client


def make_mock_llm(response_text=SAMPLE_LLM_RESPONSE):
    llm = AsyncMock()
    mock_response = MagicMock()
    mock_response.content = response_text
    llm.ainvoke.return_value = mock_response
    return llm


# ---------- Tests ----------

class TestBusinessRuleExtractorInit:
    def test_init_stores_codebase_and_llm(self):
        """It should store the codebase client and LLM on construction."""
        codebase = make_mock_codebase()
        llm = make_mock_llm()
        extractor = BusinessRuleExtractor(codebase_client=codebase, llm=llm)
        assert extractor.codebase is codebase
        assert extractor.llm is llm

    def test_init_sets_default_max_retries(self):
        """Default retry count should be 3, matching existing agent pattern."""
        extractor = BusinessRuleExtractor(make_mock_codebase(), make_mock_llm())
        assert extractor.max_retries == 3


class TestBusinessRuleExtractorExtract:
    @pytest.mark.asyncio
    async def test_extract_returns_list(self):
        """extract() must return a list, even if LLM output is minimal."""
        extractor = BusinessRuleExtractor(make_mock_codebase(), make_mock_llm())
        result = await extractor.extract("dvwa")
        assert isinstance(result, list)

    @pytest.mark.asyncio
    async def test_extract_each_rule_has_required_keys(self):
        """Each extracted rule must have: id, condition, enforcement_point, sink, confidence."""
        extractor = BusinessRuleExtractor(make_mock_codebase(), make_mock_llm())
        rules = await extractor.extract("dvwa")
        required_keys = {"id", "condition", "enforcement_point", "sink", "confidence"}
        for rule in rules:
            assert required_keys.issubset(set(rule.keys())), (
                f"Rule missing keys. Got: {set(rule.keys())}"
            )

    @pytest.mark.asyncio
    async def test_extract_confidence_is_float_between_0_and_1(self):
        """Confidence score must be a float in [0.0, 1.0]."""
        extractor = BusinessRuleExtractor(make_mock_codebase(), make_mock_llm())
        rules = await extractor.extract("dvwa")
        for rule in rules:
            assert isinstance(rule["confidence"], float)
            assert 0.0 <= rule["confidence"] <= 1.0

    @pytest.mark.asyncio
    async def test_extract_calls_codebase_search(self):
        """It must query the codebase for session/auth/security patterns."""
        codebase = make_mock_codebase()
        extractor = BusinessRuleExtractor(codebase, make_mock_llm())
        await extractor.extract("dvwa")
        assert codebase.search.called or codebase.get_core_logic.called

    @pytest.mark.asyncio
    async def test_extract_retries_on_invalid_json(self):
        """It should retry up to max_retries times when LLM returns invalid JSON."""
        bad_response = MagicMock()
        bad_response.content = "this is not json at all"

        good_response = MagicMock()
        good_response.content = SAMPLE_LLM_RESPONSE

        llm = AsyncMock()
        llm.ainvoke.side_effect = [bad_response, bad_response, good_response]

        extractor = BusinessRuleExtractor(make_mock_codebase(), llm)
        rules = await extractor.extract("dvwa")
        assert len(rules) > 0
        assert llm.ainvoke.call_count == 3

    @pytest.mark.asyncio
    async def test_extract_returns_empty_list_on_total_llm_failure(self):
        """If all retries fail, return empty list — never raise."""
        llm = AsyncMock()
        bad = MagicMock()
        bad.content = "garbage"
        llm.ainvoke.return_value = bad

        extractor = BusinessRuleExtractor(make_mock_codebase(), llm, max_retries=2)
        result = await extractor.extract("dvwa")
        assert result == []
