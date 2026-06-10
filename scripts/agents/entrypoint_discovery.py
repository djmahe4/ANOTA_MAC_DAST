import os
import re
from typing import List, Dict, Any

class EntrypointDiscovery:
    """
    Agent responsible for autonomously discovering all logical entrypoints 
    (challenges) within a repository using the codebase knowledge graph.
    """
    def __init__(self, codebase_client):
        self.codebase = codebase_client

    async def find_all(self, base_dir: str = "vulnerabilities") -> List[Dict[str, Any]]:
        """
        Recursively finds all 'index.php' files or high-signal entry points 
        under the specified base directory.
        """
        # 1. Search graph for all index.php files
        # We search for the filename since 'name' property often excludes the path
        nodes = self.codebase.search(name_pattern="index\\.php$", label="File", search_type="graph", limit=500)
        
        challenges = []
        if isinstance(nodes, list):
            for node in nodes:
                path = node.get("file_path") or node.get("name")
                if path and base_dir in path:
                    # Extract the challenge name (e.g. 'csrf' from 'vulnerabilities/csrf/index.php')
                    parts = path.split("/")
                    try:
                        idx = parts.index(base_dir)
                        if len(parts) > idx + 1:
                            name = parts[idx + 1]
                            challenges.append({
                                "name": name,
                                "path": path,
                                "node_id": node.get("id")
                            })
                    except ValueError:
                        continue
        
        # Deduplicate by name
        seen = set()
        unique_challenges = []
        for c in sorted(challenges, key=lambda x: x['name']):
            if c['name'] not in seen:
                unique_challenges.append(c)
                seen.add(c['name'])
                
        return unique_challenges
