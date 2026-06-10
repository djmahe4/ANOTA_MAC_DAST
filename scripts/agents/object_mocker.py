"""
ObjectMocker
------------
Given an FSM and a list of entry points, generates Python mock class stubs
with ANOTA instrumentation hooks wired in.

The generated code is designed to be cross-file state carriers: each mock
object holds the mutable session/struct state that must persist across multiple
simulated file executions in the MAC-DAST attack loop.

Vibe-auditor checklist:
  [x] LLM calls wrapped in try/except with retry loop
  [x] Returns [] on total failure — never raises
  [x] Generated code validated as syntactically correct Python (ast.parse)
  [x] ANOTA primitives enforced in post-processing if LLM omits them
  [x] Typed public API
  [x] No hardcoded paths
"""

import ast
import json
import re
import textwrap
from typing import Any

_REQUIRED_MOCK_KEYS = {"class_name", "entry_point", "code", "anota_hooks"}
_ANOTA_PRIMITIVES = {"ANOTA_TAINT", "ANOTA_WATCH", "ANOTA_EXECUTION", "ANOTA_SYSCALL"}

_MOCK_PROMPT = """\
You are a security test engineer. Given the FSM and entry points below for the target application,
generate Python mock class stubs that carry application state across file boundaries.

FSM:
{fsm_json}

ENTRY POINTS (files/endpoints that initiate state transitions):
{entry_points_json}

Each mock must:
1. Be a Python class (dataclass-style) that holds ALL mutable state fields implied by the FSM guards.
2. Include a `set(key, value)` and `get(key, default=None)` interface.
3. Include ANOTA instrumentation hooks as a separate `anota_hooks` list.
   - Use ANOTA_TAINT for source inputs.
   - Use ANOTA_WATCH for state fields that must not change outside the allowed transition.
   - Use ANOTA_EXECUTION for gates that must hold before a transition fires.
4. The `code` field must be valid, runnable Python (no imports needed for the class body).

OUTPUT FORMAT — return ONLY valid JSON:
{{
  "mocks": [
    {{
      "class_name": "MockSessionName",
      "entry_point": "filename.php or endpoint",
      "code": "class MockSessionName:\\n    def __init__(self):\\n        ...",
      "anota_hooks": [
        "ANOTA_TAINT(session, sanitization=[], Sink=[some_sink])",
        "ANOTA_WATCH.BLOCK(session, 'W', key='security')"
      ]
    }}
  ]
}}

CRITICAL: Return ONLY valid JSON. No markdown fences, no prose.
"""

# Fallback mock stub injected if LLM produces no valid ANOTA hooks
_FALLBACK_HOOK_TEMPLATE = (
    "ANOTA_TAINT({varname}, sanitization=[], Sink=[{entry_point}_handler])"
)


def _ensure_anota_hook(mock: dict) -> dict:
    """Post-process: guarantee at least one ANOTA primitive appears in hooks."""
    hooks = mock.get("anota_hooks", [])
    if not any(p in " ".join(hooks) for p in _ANOTA_PRIMITIVES):
        varname = re.sub(r"(?<!^)(?=[A-Z])", "_", mock["class_name"]).lower()
        ep = re.sub(r"[^a-zA-Z0-9]", "_", mock["entry_point"])
        hooks.append(_FALLBACK_HOOK_TEMPLATE.format(varname=varname, entry_point=ep))
    mock["anota_hooks"] = hooks
    return mock


def _validate_python(code: str) -> bool:
    """Return True if `code` is syntactically valid Python."""
    try:
        ast.parse(textwrap.dedent(code))
        return True
    except SyntaxError:
        return False


class ObjectMocker:
    """
    Generates Python mock stubs with ANOTA hooks from an FSM + entry point list.

    Args:
        llm:         Async LangChain-compatible LLM.
        max_retries: JSON parse retry count (default 3).
    """

    def __init__(self, llm: Any, max_retries: int = 3) -> None:
        self.llm = llm
        self.max_retries = max_retries

    async def generate_mocks(self, fsm: dict, entry_points: list[str]) -> list[dict]:
        """
        Generate mock stubs for each entry point.
        Returns a list of mock spec dicts. Returns [] on total failure.
        """
        prompt = _MOCK_PROMPT.format(
            fsm_json=json.dumps(fsm, indent=2),
            entry_points_json=json.dumps(entry_points, indent=2),
        )

        for attempt in range(self.max_retries):
            retry_hint = ""
            if attempt > 0:
                retry_hint = "\n\nCRITICAL: Previous response was not valid JSON. Return ONLY the JSON object."

            try:
                response = await self.llm.ainvoke(prompt + retry_hint)
                content = response.content

                match = re.search(r"(\{.*\})", content, re.DOTALL)
                if not match:
                    continue

                data = json.loads(match.group(1))
                raw_mocks = data.get("mocks", [])

                validated: list[dict] = []
                for m in raw_mocks:
                    # Key validation
                    if not _REQUIRED_MOCK_KEYS.issubset(set(m.keys())):
                        continue
                    # Syntax validation on generated code
                    if not _validate_python(m.get("code", "")):
                        continue
                    # Ensure hooks list is list[str]
                    if not isinstance(m.get("anota_hooks"), list):
                        m["anota_hooks"] = []
                    m["anota_hooks"] = [str(h) for h in m["anota_hooks"]]
                    # Guarantee at least one ANOTA primitive
                    m = _ensure_anota_hook(m)
                    validated.append(m)

                if validated:
                    return validated

            except (json.JSONDecodeError, KeyError, AttributeError):
                continue
            except Exception:
                continue

        return []
