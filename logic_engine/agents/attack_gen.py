import os
import json
import re
from logic_engine.agent_config import AgentConfig

class AttackGenerator:
    """
    Synthesizes context-aware logic attacks using Qwen 2.5 Coder.
    """
    def __init__(self, memory_controller):
        self.memory = memory_controller
        self.llm = AgentConfig.get_llm("coder")
        
        # Load prompt template
        prompt_path = os.path.join("agents", "prompts", "logic_attack.txt")
        with open(prompt_path, "r") as f:
            self.template = f.read()

    async def generate(self, trace_id, task="Identify and exploit the logic flaw.", blm=None):
        """
        Retrieves context and generates an attack hypothesis with a 3-pass retry loop for JSON robustness.
        """
        # 1. Fetch multi-tier context
        context = await self.memory.get_context_for_trace(trace_id)
        
        # 2. Extract state summary for prompt
        episodic = context["episodic"]
        source = episodic.get("source", "unknown")
        state_summary = json.dumps(episodic.get("state", {}))
        semantic_context = json.dumps(context["semantic"])
        entry_point = episodic.get("state", {}).get("server", {}).get("PHP_SELF", "unknown")
        
        # 3. Construct Prompt
        # Added 'observations' context to help agent see previous failures/redirects
        base_prompt = self.template.format(
            source=source,
            entry_point=entry_point,
            state_summary=state_summary,
            semantic_context=semantic_context
        )
        
        # Inject task and blm into the prompt
        base_prompt += f"\n\nTASK:\n{task}"
        if blm:
            base_prompt += f"\n\nBUSINESS LOGIC MODEL:\n{json.dumps(blm, indent=2)}"
        
        # 4. Strategy: Check if we are being redirected
        headers = episodic.get("state_data", {}).get("headers_out", [])
        if any("Location:" in h for h in headers):
            # We are being redirected! Add this as a hint to the agent.
            base_prompt += "\n[CRITICAL HINT]: The previous request resulted in a REDIRECT. Use a 'pre_step' to satisfy the requirements of the redirect target (e.g., authentication) before attacking the original target."
        
        # 4. Retry loop for LLM JSON robustness
        for attempt in range(3):
            prompt = base_prompt
            if attempt > 0:
                prompt += "\n\nCRITICAL: Your previous response was not valid JSON. Return ONLY a valid JSON object."
                
            response = await self.llm.ainvoke(prompt)
            content = response.content
            
            # 5. Robust JSON extraction
            json_match = re.search(r'(\{.*\})', content, re.DOTALL)
            if json_match:
                try:
                    return json.loads(json_match.group(1))
                except json.JSONDecodeError:
                    pass
                    
        return {
            "error": "LLM failed to return valid JSON after 3 attempts",
            "hypothesis": "FAILED_TO_PARSE",
            "raw": content
        }
