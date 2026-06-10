import json
import re
from logic_engine.agent_config import AgentConfig

class LogicModelingAgent:
    """
    Analyzes execution traces and code snippets to build a 
    Business Logic Model (BLM) of the application.
    """
    def __init__(self, memory_controller):
        self.memory = memory_controller
        self.llm = AgentConfig.get_llm("reasoning")

    async def build_model(self, trace_id):
        """
        Synthesizes a BLM from the given trace and its associated context.
        """
        context = await self.memory.get_context_for_trace(trace_id)

        # Get target script from context if available
        target_script = context.get("episodic", {}).get("state_data", {}).get("PHP_SELF", "")

        # Fetch structural dependencies and build summary
        structural_summary = ""
        if target_script:
            # Use unified search
            deps = self.memory.codebase.search(
                query=f"dependencies of {target_script}",
                limit=10,
                search_type="graph"
            )

            # Pre-process: Filter out already known semantic context and extract complexity
            known_files = {ctx.get("file") for ctx in context.get("semantic", []) if ctx.get("file")}

            summary_lines = []
            for dep in deps:
                if isinstance(dep, dict) and dep.get("name") not in known_files:
                    # Inject complexity hint based on degree
                    complexity = dep.get("degree", 0)
                    complexity_label = "HIGH" if complexity > 5 else "LOW"
                    summary_lines.append(f"- {dep.get('name')} (Complexity: {complexity_label})")

            structural_summary = "\n".join(summary_lines)

        semantic_context = json.dumps(context.get("semantic", []))

        episodic = context.get("episodic", {})
        state_data = episodic.get("state_data", {})

        http_status = state_data.get("http_status", "Unknown")
        http_body = state_data.get("http_body", "")
        runtime_error = state_data.get("runtime_error", "")

        # Optionally, get architecture overview
        architecture = self.memory.codebase.get_architecture() if hasattr(self.memory.codebase, 'get_architecture') else {}

        prompt = f"""
You are the MAC-DAST Logic Modeling Agent.
Your goal is to build a "Business Logic Model" (BLM) of the target application's state machine.

CODE CONTEXT (Source Files Hit):
{semantic_context}

STRUCTURAL DEPENDENCIES (High-Signal Summary):
{structural_summary}

RUNTIME CONTEXT (What the application actually outputted):
HTTP Status: {http_status}
HTTP Body (HTML/Output):
{http_body}

RUNTIME ERRORS (If any):
{runtime_error}

HIGH-LEVEL ARCHITECTURE:
{json.dumps(architecture, indent=2)[:2000]}

INSTRUCTIONS:
1. Identify the "Critical Path": What is the main logic this code is trying to perform? Look closely at the HTTP Body to see what the user actually sees (e.g., a login form, an error, or the target feature).
2. Identify "Gatekeepers": What checks (if/switch/die) prevent the logic from executing? (e.g. auth checks, CSRF tokens, input validation).
3. Identify "State Dependencies": What specific variables in $_SESSION, $_COOKIE, or $GLOBALS control these gatekeepers?
4. Identify "Transitions": How does the application move from one state to another (e.g. successful login sets $_SESSION['user']).
5. MODEL THE LOGIC: Create a high-level summary of the business logic flow.

OUTPUT FORMAT:
Return a JSON object with:
- "logic_flow": A step-by-step description of the intended logic.
- "gatekeepers": A list of specific checks and their conditions.
- "required_state": A suggested "ideal" state (SESSION/ENV/GLOBALS) to reach the deepest logic.
- "prerequisites": A list of states or rules that must be satisfied first (e.g., ["Authenticated", "DBMS_Connected"]).
- "vulnerability_hypotheses": Potential logic flaws based on the seen code and output.
"""
        response = await self.llm.ainvoke(prompt)
        content = response.content
        
        # Robust JSON extraction
        json_match = re.search(r'(\{.*\})', content, re.DOTALL)
        if json_match:
            try:
                blm = json.loads(json_match.group(1))
                # Project the state if it was successfully parsed
                state_name = f"State_{trace_id}"
                self.memory.projector.materialize_state(state_name, json.dumps(blm, indent=2))
                return blm
            except json.JSONDecodeError:
                pass
                
        return {"logic_flow": "Unknown", "gatekeepers": [], "required_state": {}}
