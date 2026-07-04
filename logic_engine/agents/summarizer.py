import json
from logic_engine.agent_config import AgentConfig

class CodeSummarizerAgent:
    """
    Subagent dedicated to extracting high-signal business logic from large source files
    by leveraging codebase-memory-mcp commands, avoiding raw text truncation.
    """
    def __init__(self, memory_controller):
        self.memory = memory_controller
        self.llm = AgentConfig.get_llm("reasoning")

    async def summarize(self, file_path):
        """
        Extracts structural definitions and semantic hotspots using MCP tools,
        then synthesizes a business rule summary.
        """
        # 1. Structural Extract: Find what's defined in this file (Functions, Methods, Classes)
        # We query the graph for nodes matching the file path.
        nodes = self.memory.codebase.search(name_pattern=f".*{file_path}.*", search_type="graph", limit=50)
        
        defined_structures = []
        if isinstance(nodes, list):
            for n in nodes:
                # Skip the module/file itself, focus on internal logic blocks
                if n.get("label") in ["Function", "Method", "Class"]:
                    defined_structures.append(f"- {n.get('label')}: {n.get('name')} (Complexity: {n.get('complexity', 0)})")
        
        structural_context = "\n".join(defined_structures) if defined_structures else "Procedural Script (No isolated functions)"

        # 2. Semantic Hotspots: Search for state mutations and gatekeepers in this specific file
        # We use a regex pattern targeting common PHP business logic vectors.
        hotspot_pattern = r"\$_SESSION|\$_POST|\$_GET|\$_COOKIE|UPDATE|INSERT|SELECT|DELETE|mysqli_|PDO|die\(|header\("
        semantic_search = self.memory.codebase.search(query=hotspot_pattern, search_type="code", limit=50)
        
        hotspots = []
        if isinstance(semantic_search, list):
            for res in semantic_search:
                # Ensure the finding is in our target file
                if file_path in str(res.get("file", "")):
                    match_lines = res.get("match_lines", [])
                    hotspots.append(f"Hotspot at lines {match_lines}")

        hotspot_context = "\n".join(hotspots) if hotspots else "No standard state mutations found."

        # 3. Read the actual file content but we don't dump it blindly.
        # If the file is small, we include it. Otherwise, we rely entirely on the MCP extracts.
        raw_code = ""
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                for line in f: raw_code += line
        except Exception:
            pass

        code_to_show = raw_code if len(raw_code) < 10000 else f"FILE TOO LARGE. RELY ON EXTRACTED STRUCTURES:\n{structural_context}\n{hotspot_context}"

        prompt = f"""
You are the MAC-DAST Code Summarization Subagent.
Your task is to extract the critical business logic from the following file: {file_path}

STRUCTURAL DEFINITIONS IN THIS FILE:
{structural_context}

SEMANTIC HOTSPOTS (State Mutations / Gatekeepers):
{hotspot_context}

RAW CODE / CONTEXT:
```
{code_to_show}
```

Focus ONLY on:
1. Gatekeepers: Authentication, authorization, CSRF token checks, or input validation.
2. State Mutations: Database inserts/updates, session modifications, or file writes.
3. Execution Flow: How the file handles requests (e.g., switches, main if-blocks).

Return ONLY the condensed business rules and critical code snippets.
"""
        response = await self.llm.ainvoke(prompt)
        return response.content

