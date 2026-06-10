"""
StateDiagramBuilder (Verbose & Multi-Agent)
-------------------------------------------
Hierarchical FSM synthesis:
1. Architect: High-level state discovery.
2. Boundary Analyzer: Pinpoints state carriers (cookies, session, env).
3. Transition Weaver: Links rules and prerequisites into a valid state graph.
"""

import json
import re
import asyncio
from typing import Any, List, Dict

_ARCHITECT_PROMPT = """\
You are a security architect. Analyze the provided BUSINESS RULES and identify the 
CORE LOGICAL STATES of the application.

RULES:
{rules_json}

INSTRUCTIONS:
1. Group rules into logical application states (e.g. Unauthenticated, SessionEstablished, AuthenticatedAdmin).
2. Define the "Exit Conditions" for each state.
3. Ensure you cover states for all identified challenges (CSRF, SQLi, etc.).

OUTPUT FORMAT:
{{
  "states": ["State1", "State2", ...],
  "definitions": {{
     "StateName": "Detailed description of what this state represents"
  }}
}}
"""

_BOUNDARY_PROMPT = """\
You are a state boundary analyst. For each identified STATE, pinpoint the EXACT 
VARIABLE CARRIERS that maintain this state in memory.

STATES:
{states_json}

BUSINESS RULES:
{rules_json}

INSTRUCTIONS:
1. Identify specific keys in $_SESSION, $_COOKIE, $_POST, $_GET, or $GLOBALS.
2. Example: "Authenticated" state is carried by $_SESSION['user_id'] and $_SESSION['username'].
3. Example: "SecurityContext" is carried by $_COOKIE['security'].

OUTPUT FORMAT:
{{
  "state_carriers": {{
     "StateName": ["$_SESSION['key']", "$_COOKIE['name']", ...]
  }}
}}
"""

_WEAVER_PROMPT = """\
You are a security transition weaver. Construct the complete FSM TRANSITIONS 
linking all logical states using the provided rules and prerequisites.

STATES:
{states_json}
CARRIERS:
{carriers_json}
RULES:
{rules_json}

INSTRUCTIONS:
1. Every Rule ID must be a "guard" on a transition. You MAY combine multiple rule IDs into a single transition guard (e.g. guard: "AUTH-1, AUTH-2") if they protect the same logical state.
2. If Rule R2 has prerequisite R1, the transition for R2 must originate from the state reached by R1.
3. Include the "trigger" (HTTP verb + URL).
4. Ensure the mermaid_src is a valid stateDiagram-v2.

OUTPUT FORMAT:
{{
  "transitions": [
    {{
      "from": "SourceState",
      "to":   "TargetState",
      "trigger": "POST login.php",
      "guard": "AUTH-1",
      "description": "User logs in"
    }}
  ],
  "mermaid_src": "stateDiagram-v2\\n  ..."
}}
"""

class StateDiagramBuilder:
    def __init__(self, llm: Any, max_retries: int = 3) -> None:
        self.llm = llm
        self.max_retries = max_retries

    async def build(self, rules: List[Dict], target: str) -> Dict:
        # 1. Architecting
        print("    [>] Architect defining high-level states...")
        arch_res = await self.llm.ainvoke(_ARCHITECT_PROMPT.format(rules_json=json.dumps(rules, indent=2)))
        arch_data = self._extract_json(arch_res.content) or {"states": ["Unauthenticated", "Authenticated"]}
        
        # 2. Boundary Analysis
        print("    [>] Boundary Analyzer pinpointing state carriers...")
        bound_res = await self.llm.ainvoke(_BOUNDARY_PROMPT.format(
            states_json=json.dumps(arch_data, indent=2),
            rules_json=json.dumps(rules, indent=2)
        ))
        bound_data = self._extract_json(bound_res.content) or {"state_carriers": {}}
        
        # 3. Weaving
        print("    [>] Weaver constructing transition graph...")
        weaver_prompt = _WEAVER_PROMPT.format(
            states_json=json.dumps(arch_data, indent=2),
            carriers_json=json.dumps(bound_data, indent=2),
            rules_json=json.dumps(rules, indent=2)
        )
        
        for attempt in range(self.max_retries):
            weaver_res = await self.llm.ainvoke(weaver_prompt)
            weaver_data = self._extract_json(weaver_res.content)
            
            if weaver_data and "transitions" in weaver_data:
                # Basic validation
                input_rule_ids = {r["id"] for r in rules}
                found_rule_ids = set()
                for t in weaver_data["transitions"]:
                    guard = t.get("guard", "")
                    for rid in input_rule_ids:
                        if rid in str(guard):
                            found_rule_ids.add(rid)
                
                # Partial coverage check
                coverage = len(found_rule_ids) / len(input_rule_ids) if input_rule_ids else 1.0
                if coverage < 0.7:
                    print(f" [DEBUG] FSM Weaver coverage too low ({coverage:.1%}). Retrying...")
                    if attempt < self.max_retries - 1:
                        continue

                # Return whatever we have on final attempt or if coverage is decent
                return {
                    "states": arch_data["states"],
                    "definitions": arch_data.get("definitions", {}),
                    "carriers": bound_data.get("state_carriers", {}),
                    "transitions": weaver_data["transitions"],
                    "mermaid_src": weaver_data.get("mermaid_src", "")
                }
        
        return {"states": arch_data["states"], "transitions": [], "error": "FSM Synthesis failed"}

    def _extract_json(self, content):
        match = re.search(r"(\{.*\})", content, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except:
                pass
        return None
