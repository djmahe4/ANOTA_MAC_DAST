"""
DataFlowAgent
-------------
Traces data flow from source (user input) to sink (database, shell, etc.)
using the codebase knowledge graph and call stack analysis.
"""

import json
import re
import os
from typing import List, Dict, Any

class DataFlowAgent:
    def __init__(self, codebase_client, llm):
        self.codebase = codebase_client
        self.llm = llm

    async def map_challenge_flow(self, category_path: str) -> Dict[str, Any]:
        """
        Maps all data flows within a specific challenge directory.
        Identifies Sources (GET/POST/JSON), Gatekeepers (Auth/Tokens), and Sinks (SQL/Exec).
        """
        print(f"  [>] DataFlowAgent analyzing {category_path}...")
        
        # 1. Discover all files (Modules) in this folder
        files = self.codebase.search(name_pattern=f".*{category_path}.*\\.php$", label="Module", search_type="graph", limit=10)
        
        # Grab actual file contents so the LLM can see the logic
        file_contents = {}
        if isinstance(files, list):
            for f in files:
                file_path = f.get("file_path") or f.get("name")
                if file_path and os.path.exists(os.path.join(self.codebase.root_path, file_path)):
                    try:
                        with open(os.path.join(self.codebase.root_path, file_path), "r", encoding="utf-8") as file_obj:
                            file_contents[file_path] = file_obj.read()
                    except Exception:
                        pass
        
        # 2. Search for sinks semantically (split into multiple to avoid regex CLI issues)
        sinks = []
        for p in ["mysqli_", "PDO::", "system", "exec", "eval", "file_put_contents", "header"]:
            sinks.extend(self.codebase.search(query=p, search_type="code", limit=10, file_pattern=category_path))
        
        # 3. Search for sources (split to avoid regex CLI issues)
        sources = []
        for p in ["\\$_GET", "\\$_POST", "\\$_COOKIE", "php://input", "json_decode"]:
            sources.extend(self.codebase.search(query=p, search_type="code", limit=10, file_pattern=category_path))
        
        # 4. Use LLM to synthesize the data flow paths
        prompt = f"""
You are a data flow analyst. Given the following code artifacts from {category_path},
identify the primary logical paths from user input to sensitive sinks.

SOURCE CODE:
{json.dumps(file_contents, indent=2)}

SOURCES (Inputs found via grep):
{json.dumps(sources, indent=2)}

SINKS (Sensitive Operations):
{json.dumps(sinks, indent=2)}

INSTRUCTIONS:
- Identify flows for ALL PHP files provided in the SOURCE CODE, not just index.php.
- For each flow, specify the 'target_script' (relative path), 'http_method' (GET/POST), and 'payload_type' (form-data/JSON).
- If you see `php://input` or `json_decode`, set 'payload_type' to 'JSON'.
- CRITICAL: Do NOT output placeholder text like "Step1", "Step2", or "e.g. CSRF". You MUST use exact function names (e.g. `dvwaDatabaseConnect`), exact variable names (e.g. `$_POST['id']`), or exact file names from the provided context. If you don't know the vulnerability type, write "Business Logic Flaw".

OUTPUT FORMAT:
{{
  "flows": [
    {{
      "id": "FLOW-1",
      "target_script": "exact/path/to/script.php",
      "http_method": "POST",
      "payload_type": "JSON",
      "source": "Exact variable name (e.g. $_POST['username'])",
      "path": ["exact_function_name_1", "exact_function_name_2"],
      "sink": "Exact sink function (e.g. mysqli_query)",
      "vulnerability_type": "Specific vulnerability name (e.g. Authorization Bypass)"
    }}
  ]
}}
"""
        res = await self.llm.ainvoke(prompt)
        match = re.search(r"(\{.*\})", res.content, re.DOTALL)
        if match:
            return json.loads(match.group(1))
        return {"flows": []}
