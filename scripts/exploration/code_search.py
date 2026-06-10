from interface.memory.codebase import CodebaseMemoryClient
import json
client = CodebaseMemoryClient(project_name="home-kali-Desktop-mac-blm-dast-eval-dvwa")
res = client.search(query="password", search_type="code", limit=5)
print(f"Results for password: {len(res)}")
if res: print(json.dumps(res[0], indent=2))