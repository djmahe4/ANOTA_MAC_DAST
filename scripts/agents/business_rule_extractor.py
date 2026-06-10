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
      "state_carriers": ["List of exact variables: $_COOKIE['name'], $_SESSION['key'], etc."],
      "sink": "Downstream resource or operation protected by the rule",
      "confidence": 0.0 to 1.0,
      "prerequisites": ["List of other RULE-IDs that must be satisfied first"]
    }}
  ]
}}

RULES:
- Only extract rules grounded in the provided code snippets.
- **PINPOINT STATE**: For each rule, identify the exact variable name (cookie, session, or global) that carries the state.
- Confidence reflects how clearly the rule is encoded in the code.
- Confidence reflects how clearly the rule is encoded in the code (1.0 = explicit guard, 0.5 = implied).
- Identify dependencies: If logic depends on a session variable set by another rule, list that rule ID in "prerequisites".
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

    async def extract(self, target: str, category_path: str = None) -> list[dict]:
        """
        Run RRF-style codebase search then ask LLM to structure results as rules.

        Returns a list of rule dicts. Never raises — returns [] on total failure.
        """
        # 1. Static discovery — query codebase index
        if category_path:
            # Broader pattern for local files to capture everything logic-related
            search_query = ".*" 
            file_filter = f".*{category_path}.*"
        else:
            search_query = "session|authenticate|security|level|access|control|guard|check"
            file_filter = None
        
        try:
            search_results = self.codebase.search(
                query=search_query,
                search_type="code",
                limit=30,
                file_pattern=file_filter
            )
        except Exception:
            search_results = []

        try:
            core_logic = self.codebase.get_core_logic()
            if category_path:
                core_logic = [n for n in core_logic if category_path in (n.get("file") or n.get("file_path") or "")]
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
            # Added instruction to ignore global boilerplate
            instruction = prompt
            if category_path:
                instruction += f"\nCRITICAL: Focus ONLY on logic rules unique to the \"{category_path}\" directory. Ignore global DVWA infrastructure if it does not contain challenge-specific logic."
            
            retry_hint = ""
            if attempt > 0:
                retry_hint = "\n\nCRITICAL: Return ONLY valid JSON. No markdown, no prose."

            try:
                response = await self.llm.ainvoke(instruction + retry_hint)
                content = response.content
                print(f" [DEBUG] Extractor raw LLM output: {content[:200]}...")

                match = re.search(r"(\{.*\})", content, re.DOTALL)
                if not match:
                    print(" [DEBUG] Extractor failed to find JSON in LLM output.")
                    continue

                data = json.loads(match.group(1))
                print(f" [DEBUG] Extractor successfully parsed {len(data.get('rules', []))} rules.")
                
                raw_rules = data.get("rules", [])
                # print("RULES (Summary):")
                # for j in raw_rules:
                #    print(f"  - {j.get('id')}: {j.get('condition')} (Prereqs: {j.get('prerequisites', [])})")

                # 4. Validate and normalise each rule
                rules = []
                for rule in raw_rules:
                    # Ensure basic identification keys are present
                    if "id" not in rule or "condition" not in rule:
                        continue
                    
                    # Default missing optional/new keys instead of skipping
                    rule.setdefault("enforcement_point", "Unknown")
                    rule.setdefault("state_carriers", [])
                    rule.setdefault("sink", "Sensitive State")
                    rule.setdefault("confidence", 0.5)
                    rule.setdefault("prerequisites", [])

                    # Clamp confidence to [0.0, 1.0] and coerce to float
                    try:
                        rule["confidence"] = float(max(0.0, min(1.0, rule["confidence"])))
                    except (TypeError, ValueError):
                        rule["confidence"] = 0.5
                    
                    # Ensure prerequisites is a list
                    if not isinstance(rule["prerequisites"], list):
                        rule["prerequisites"] = []
                        
                    rules.append(rule)

                if rules:
                    return rules

            except (json.JSONDecodeError, KeyError, AttributeError):
                continue
            except Exception:
                continue

        return []
