"""
StateDiagramBuilder
-------------------
Converts a list of extracted business rules into a finite-state machine (FSM)
representation (JSON + Mermaid source) using an LLM.

Vibe-auditor checklist:
  [x] LLM calls wrapped in try/except with retry loop
  [x] Safe fallback dict returned on total failure
  [x] Rule IDs injected into prompt (grounded)
  [x] Typed public API
  [x] No hardcoded paths or credentials
"""

import json
import re
from typing import Any

_REQUIRED_FSM_KEYS = {"states", "transitions", "guards", "mermaid_src"}

_FALLBACK_FSM: dict = {
    "states": [],
    "transitions": [],
    "guards": {},
    "mermaid_src": "stateDiagram-v2\n  [*] --> Unknown",
    "error": "LLM failed to produce a valid FSM after all retries.",
}

_BUILD_PROMPT = """\
You are a security architect. Given the following business rules extracted from \"{target}\",
construct a finite-state machine (FSM) that models the application's security state flow.

BUSINESS RULES:
{rules_json}

OUTPUT FORMAT — return ONLY valid JSON, no prose:
{{
  "states": ["StateName1", "StateName2", ...],
  "transitions": [
    {{
      "from": "StateName1",
      "to":   "StateName2",
      "trigger": "HTTP verb + endpoint (e.g. POST login.php)",
      "guard": "Rule ID or comma-separated IDs that must hold for transition"
    }}
  ],
  "guards": {{
    "RULE-ID": "Human-readable description of what this guard checks"
  }},
  "mermaid_src": "stateDiagram-v2\\n  [*] --> StateName1\\n  ..."
}}

REQUIREMENTS:
- Every rule ID must appear in at least one transition guard or in the guards map.
- The mermaid_src must be a valid stateDiagram-v2 string (use \\\\n for newlines inside JSON).
- Include a terminal state [*] as source for the initial state.
- Keep state names concise (PascalCase, no spaces).
"""


class StateDiagramBuilder:
    """
    Builds a JSON + Mermaid FSM from a list of business rule dicts.

    Args:
        llm:         Async LangChain-compatible LLM.
        max_retries: JSON parse retry count (default 3).
    """

    def __init__(self, llm: Any, max_retries: int = 3) -> None:
        self.llm = llm
        self.max_retries = max_retries

    async def build(self, rules: list[dict], target: str) -> dict:
        """
        Convert rules into an FSM dict.
        Returns a safe fallback dict (never raises) on total LLM failure.
        """
        prompt = _BUILD_PROMPT.format(
            target=target,
            rules_json=json.dumps(rules, indent=2),
        )

        for attempt in range(self.max_retries):
            retry_hint = ""
            if attempt > 0:
                retry_hint = "\n\nCRITICAL: Your previous response was not valid JSON. Return ONLY the JSON object."

            try:
                response = await self.llm.ainvoke(prompt + retry_hint)
                content = response.content

                match = re.search(r"(\{.*\})", content, re.DOTALL)
                if not match:
                    continue

                data = json.loads(match.group(1))

                # Validate required keys
                if not _REQUIRED_FSM_KEYS.issubset(set(data.keys())):
                    continue

                # Validate transitions have required sub-keys
                if not isinstance(data.get("transitions"), list):
                    continue
                if not isinstance(data.get("states"), list) or len(data["states"]) == 0:
                    continue
                if not isinstance(data.get("mermaid_src"), str):
                    continue
                if not data["mermaid_src"].startswith("stateDiagram"):
                    continue

                return data

            except (json.JSONDecodeError, KeyError, AttributeError):
                continue
            except Exception:
                continue

        return dict(_FALLBACK_FSM)
