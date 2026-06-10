"""
BusinessRuleExtractor
---------------------
RAG agent that combines codebase semantic search (CodebaseMemoryClient) with
an LLM to extract structured business rules from a target codebase.

Vibe-auditor checklist:
  [x] All external calls (LLM) wrapped in try/except
  [x] Retry loop (max_retries, matching existing agent pattern)
  [x] No bare except
  [x] Typed public API
  [x] No hardcoded paths
"""

import json
import re
from typing import Any

# JSON schema each rule must conform to
_REQUIRED_RULE_KEYS = {"id", "condition", "enforcement_point", "sink", "confidence"}

_EXTRACTION_PROMPT = """\
You are a security analyst. Given the following codebase index results for target \"{target}\",
extract all distinct BUSINESS RULES that control authentication, authorisation, data access,
or security state.

CODEBASE SEARCH RESULTS (session/auth/security patterns):
{search_results}

CORE LOGIC NODES (high-centrality functions):
{core_logic}

OUTPUT FORMAT — return ONLY valid JSON, no prose:
{{
  "rules": [
    {{
      "id": "RULE-ID (e.g. AUTH-1)",
      "condition": "Human-readable trigger condition",
      "enforcement_point": "Function or file that enforces this rule",
      "sink": "Downstream resource or operation protected by the rule",
      "confidence": 0.0 to 1.0
    }}
  ]
}}

RULES:
- Only extract rules grounded in the provided code snippets.
- Confidence reflects how clearly the rule is encoded in the code (1.0 = explicit guard, 0.5 = implied).
- Return at least one rule even if uncertain; use confidence 0.3 for weak signals.
"""


class BusinessRuleExtractor:
    """
    Extracts structured business rules from a target codebase by combining
    CodebaseMemoryClient static search with LLM reasoning.

    Args:
        codebase_client: An instance of CodebaseMemoryClient (or compatible mock).
        llm:            An async LangChain-compatible LLM (ainvoke interface).
        max_retries:    Number of LLM JSON parse retries (default 3).
    """

    def __init__(self, codebase_client: Any, llm: Any, max_retries: int = 3) -> None:
        self.codebase = codebase_client
        self.llm = llm
        self.max_retries = max_retries

    async def extract(self, target: str) -> list[dict]:
        """
        Run RRF-style codebase search then ask LLM to structure results as rules.

        Returns a list of rule dicts. Never raises — returns [] on total failure.
        """
        # 1. Static discovery — query codebase index
        try:
            search_results = self.codebase.search(
                query="session authenticate security level access control",
                search_type="code",
            )
        except Exception:
            search_results = []

        try:
            core_logic = self.codebase.get_core_logic()
        except Exception:
            core_logic = []

        # 2. Build prompt
        prompt = _EXTRACTION_PROMPT.format(
            target=target,
            search_results=json.dumps(search_results, indent=2),
            core_logic=json.dumps(core_logic, indent=2),
        )

        # 3. LLM call with JSON retry loop
        for attempt in range(self.max_retries):
            retry_hint = ""
            if attempt > 0:
                retry_hint = "\n\nCRITICAL: Return ONLY valid JSON. No markdown, no prose."

            try:
                response = await self.llm.ainvoke(prompt + retry_hint)
                content = response.content

                match = re.search(r"(\{.*\})", content, re.DOTALL)
                if not match:
                    continue

                data = json.loads(match.group(1))
                raw_rules = data.get("rules", [])

                # 4. Validate and normalise each rule
                rules = []
                for rule in raw_rules:
                    # Ensure all required keys present
                    if not _REQUIRED_RULE_KEYS.issubset(set(rule.keys())):
                        continue
                    # Clamp confidence to [0.0, 1.0] and coerce to float
                    try:
                        rule["confidence"] = float(max(0.0, min(1.0, rule["confidence"])))
                    except (TypeError, ValueError):
                        rule["confidence"] = 0.5
                    rules.append(rule)

                if rules:
                    return rules

            except (json.JSONDecodeError, KeyError, AttributeError):
                continue
            except Exception:
                continue

        return []
