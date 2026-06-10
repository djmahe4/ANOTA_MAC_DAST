"""
DataFlowAgent
-------------
Traces data flow from source (user input) to sink (database, shell, etc.)
using the codebase knowledge graph and call stack analysis.
"""

import json
import re
from typing import List, Dict, Any

class DataFlowAgent:
    def __init__(self, codebase_client, llm):
        self.codebase = codebase_client
        self.llm = llm

    async def map_challenge_flow(self, category_path: str) -> Dict[str, Any]:
        """
        Maps all data flows within a specific challenge directory.
        Identifies Sources (GET/POST), Gatekeepers (Auth/Tokens), and Sinks (SQL/Exec).
        """
        print(f"  [>] DataFlowAgent analyzing {category_path}...")
        
        # 1. Discover all functions in this folder
        nodes = self.codebase.search(name_pattern=f".*{category_path}.*", label="Function", search_type="graph", limit=50)
        
        # 2. Search for sinks semantically
        sink_patterns = r"mysqli_query|PDO::|system\(|exec\(|passthru|shell_exec|eval\(|file_put_contents|fwrite"
        sinks = self.codebase.search(query=sink_patterns, search_type="code", limit=20, file_pattern=category_path)
        
        # 3. Search for sources
        source_patterns = r"\$_GET|\$_POST|\$_COOKIE|\$_REQUEST"
        sources = self.codebase.search(query=source_patterns, search_type="code", limit=20, file_pattern=category_path)
        
        # 4. Use LLM to synthesize the data flow paths
        prompt = f"""
You are a data flow analyst. Given the following code artifacts from {category_path},
identify the primary logical paths from user input to sensitive sinks.

SOURCES (Inputs):
{json.dumps(sources, indent=2)}

SINKS (Sensitive Operations):
{json.dumps(sinks, indent=2)}

FUNCTIONS/STRUCTURE:
{json.dumps(nodes, indent=2)}

OUTPUT FORMAT:
{{
  "flows": [
    {{
      "id": "FLOW-1",
      "source": "Variable or Parameter",
      "path": ["Step1", "Step2", ...],
      "sink": "Function or Operation",
      "vulnerability_type": "e.g. CSRF, SQLi, Command Injection"
    }}
  ]
}}
"""
        res = await self.llm.ainvoke(prompt)
        match = re.search(r"(\{.*\})", res.content, re.DOTALL)
        if match:
            return json.loads(match.group(1))
        return {"flows": []}
